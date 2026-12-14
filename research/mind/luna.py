"""Synthetic-only Codex adapter for actual GPT-5.6 Luna medium trials.

Requires Codex CLI with ChatGPT login and the experimental dynamic-tools protocol.
Does not read auth files, proxy private endpoints, store model reasoning, or expose
local environment tools to the experiment. Production never imports this module.
"""
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import tempfile
import threading
import time

MODEL = "gpt-5.6-luna"
EFFORT = "medium"
SERIAL_PROMPT = (
    "这是合成业务测试。输入为按时间排列的会话消息数组，按 role 理解各条消息。"
    "只按给定业务系统指令处理。仅可使用本次提供的业务工具，不检索外部资源、文件或记忆。"
    "读取工具返回的资料后继续处理。收到最终提案的接收回执后停止，只输出一个句号。"
)
READS = {"preview_day", "preview_days", "get_context", "query_objects", "review", "trace", "read_reflection_evidence"}


def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",",":"))


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


class TransportFailure(RuntimeError):
    """No comparable trial. Abort a run rather than assigning a provider outage a score."""


class Codex:
    def __init__(self):
        exe = shutil.which("codex.exe" if os.name == "nt" else "codex")
        if not exe:
            raise TransportFailure("Codex CLI is required")
        self.temp = tempfile.TemporaryDirectory(prefix="weibu-synthetic-")
        self.cwd = self.temp.name
        self.flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        auth = subprocess.run([exe,"login","status"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              cwd=self.cwd, timeout=30, creationflags=self.flags)
        if auth.returncode or b"using chatgpt" not in auth.stdout.lower() or os.environ.get("OPENAI_API_KEY"):
            raise TransportFailure("A ChatGPT login, without an API key, is required for this lab")
        argv = [exe,"app-server","--stdio","-c",'web_search="disabled"',
                "-c", 'model_reasoning_effort="medium"']
        for feature in ("apps","memories","computer_use","plugins","shell_tool","unified_exec",
                        "remote_plugin","code_mode"):
            argv += ["--disable",feature]
        self.process = subprocess.Popen(argv, cwd=self.cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, encoding="utf-8", bufsize=1,
                                        creationflags=self.flags)
        self.messages = queue.Queue()
        self.serial = 0
        self.busy = None
        self.reader = threading.Thread(target=self._read,daemon=True)
        self.reader.start()
        try:
            self.rpc("initialize", {"clientInfo":{"name":"weibu_synthetic_eval",
                     "title":"Weibu synthetic acceptance","version":"1.0.0"},
                     "capabilities":{"experimentalApi":True}})
            self.send({"method":"initialized"})
        except Exception:
            self.close()
            raise

    def _read(self):
        try:
            for line in self.process.stdout:
                if line.startswith("{"):
                    data = json.loads(line)
                    kind = data.get("method","")
                    # Content from the model is retained only at the public business interface.
                    if kind.endswith("/delta") or kind.startswith("account/"):
                        continue
                    self.messages.put(data)
        finally:
            self.messages.put(None)

    def send(self, obj):
        self.process.stdin.write(compact(obj)+"\n")
        self.process.stdin.flush()

    def receive(self, deadline):
        try:
            packet = self.messages.get(timeout=max(0,deadline-time.monotonic()))
        except queue.Empty:
            raise TransportFailure("Codex response timed out") from None
        if packet is None:
            raise TransportFailure("Codex closed unexpectedly")
        method = packet.get("method","")
        p = packet.get("params",{})
        if "error" in packet:
            raise TransportFailure(f"RPC error {packet['error'].get('code')}")
        if method == "error" and not p.get("willRetry"):
            raise TransportFailure("Codex provider error")
        if "rerout" in method.lower():
            raise TransportFailure("Model change rejected")
        if "id" in packet and method and method != "item/tool/call":
            raise TransportFailure("Unexpected request: " + method)
        if method == "item/started" and p["item"]["type"] in (
            "commandExecution","webSearch","fileChange","mcpToolCall","collabAgentToolCall"):
            raise TransportFailure("Non-business activity in trial")
        return packet

    def rpc(self, method, params):
        self.serial += 1
        self.send({"id":self.serial, "method":method, "params":params})
        deadline = time.monotonic()+90
        while True:
            p = self.receive(deadline)
            if not p.get("method") and p.get("id")==self.serial:
                return p.get("result",{})
            if p.get("method") == "item/tool/call":
                raise TransportFailure("Tool dispatch outside active turn")

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(timeout=5)
        except (BrokenPipeError, subprocess.TimeoutExpired):
            self.process.terminate()
            self.process.wait(timeout=5)
        finally:
            self.reader.join(timeout=2)
            self.process.stdout.close()
            self.temp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class Dialogue:
    """Keep one ephemeral turn open across read tool calls, with real gateway results."""
    def __init__(self, host, calls):
        self.host = host
        self.calls = calls
        self.thread = None
        self.pending = None
        self.failure = None
        self.last = {}
        self.intent = None

    def start(self, messages, tools):
        dynamic = [{"name":f["name"],"description":f["description"],"type":"function",
                    "inputSchema":f["parameters"],"deferLoading":False}
                   for f in (t["function"] for t in tools or ())]
        self.names = {f["name"] for f in dynamic}
        self.last = {}
        self.observed = {}
        system = messages[0]["content"] if messages[0]["role"] == "system" else ""
        turns = messages[1:] if system else messages
        start = self.host.rpc("thread/start", {
            "ephemeral":True, "cwd":self.host.cwd, "model":MODEL, "allowProviderModelFallback":False,
            "environments":[], "sandbox":"read-only", "approvalPolicy":"never", "selectedCapabilityRoots":[],
            "config":{"model_reasoning_effort":EFFORT,"web_search":"disabled"},
            "baseInstructions":system, "developerInstructions":SERIAL_PROMPT, "dynamicTools":dynamic})
        self.observed = {k:start.get(k) for k in ("model","modelProvider","reasoningEffort")}
        if self.observed != {"model":MODEL,"modelProvider":"openai","reasoningEffort":EFFORT} or not start["thread"].get("ephemeral"):
            raise TransportFailure("Host did not confirm Luna medium and an ephemeral session")
        self.thread = start["thread"]["id"]
        self.host.busy = self.thread
        self.host.rpc("turn/start", {"threadId":self.thread, "effort":EFFORT, "model":MODEL,
            "environments":[], "input":[{"type":"text","text":compact(turns)}]})

    def deliver(self, content):
        self.host.send({"id":self.pending["id"], "result":{"success":True,
                        "contentItems":[{"type":"inputText","text":content}]}})
        self.pending = None

    def next(self, wait_final=False):
        last_text = ""
        deadline = time.monotonic()+150
        while True:
            packet = self.host.receive(deadline)
            event = packet.get("method")
            p = packet.get("params",{})
            if p.get("threadId") and p["threadId"] != self.thread:
                if event == "item/tool/call":
                    raise TransportFailure("Cross-thread tool call")
                continue
            if event == "thread/tokenUsage/updated":
                self.last = p["tokenUsage"]["total"]
            if event == "item/completed" and p["item"]["type"]=="agentMessage":
                last_text = p["item"]["text"]
            if event == "item/tool/call":
                self.pending = packet
                if p["tool"] not in self.names:
                    raise TransportFailure("Undeclared tool")
                if wait_final:
                    return None
                return {"content":None, "tool_calls":[{"id":p["callId"],"type":"function","function":{
                    "name":p["tool"], "arguments":compact(p["arguments"])}}]}
            if event == "turn/completed":
                if p["turn"]["status"]!="completed":
                    raise TransportFailure("Unfinished turn")
                self.host.rpc("thread/unsubscribe",{"threadId":self.thread})
                self.thread = self.host.busy = None
                return {"content":last_text}

    def respond(self, messages, tools):
        started = time.monotonic()
        encoded = compact({"messages":messages,"tools":tools})
        trace = {"requestHash":digest(encoded), "bytes":len(encoded.encode()),
                 "tools":[t["function"]["name"] for t in tools or ()]}
        self.calls.append(trace)
        if not self.thread:
            self.start(messages,tools)
            previous = {}
        else:
            if not self.pending or messages[-1].get("tool_call_id") != self.pending["params"]["callId"]:
                raise TransportFailure("Unmatched tool result")
            previous = dict(self.last)
            self.deliver(messages[-1]["content"])
        result = self.next()
        if self.pending and self.pending["params"]["tool"] not in READS:
            self.deliver("已接收本次最终提案，业务结果由程序另行核验。")
            extra = self.next(wait_final=True)
            if extra is None:
                # Preserve invalid multiple proposals for the production validator.
                for _ in range(8):
                    p = self.pending["params"]
                    result["tool_calls"].append({"type":"function","id":p["callId"],"function":{
                        "name":p["tool"],"arguments":compact(p["arguments"])}})
                    self.deliver("本轮已结束。")
                    if self.next(wait_final=True) is not None:
                        break
        diff = lambda name:self.last.get(name,0)-previous.get(name,0)
        trace.update(self.observed, seconds=round(time.monotonic()-started,3),
                     usage={"prompt_tokens":diff("inputTokens"),"completion_tokens":diff("outputTokens"),
                            "reasoning_tokens":diff("reasoningOutputTokens"),"cached_tokens":diff("cachedInputTokens")},
                     output=json.loads(compact(result)))
        return result

    def request(self, messages, tools, timeout, **kwargs):
        try:
            return self.respond(messages, tools)
        except Exception as exc:
            self.failure = exc
            raise

    def finish(self):
        if self.failure:
            raise self.failure
        if self.thread:
            # A malformed read or exhausted tool loop is a model failure. No further action.
            if self.pending:
                self.host.rpc("turn/interrupt",{"threadId":self.thread,"turnId":self.pending["params"]["turnId"]})
            self.host.rpc("thread/unsubscribe",{"threadId":self.thread})
            self.host.busy = self.thread = None
