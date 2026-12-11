"""Interpret chat facts without conflating retry, scheduling, approval and ownership."""
from dataclasses import dataclass


BLOCKING_ERRORS = frozenset({
    'auth', 'not_found', 'redirect', 'request_rejected', 'tls',
    'response_format', 'http_error', 'processing',
})


@dataclass(frozen=True)
class JobState:
    active: bool
    retryable: bool
    approval: bool

    def queue_wait(self, row, stamp):
        """Reason the delivery head must wait. Manual retry has a separate entry."""
        if not self.retryable:
            return 'not_retryable'
        if row['available_at'] > stamp:
            return 'backoff'
        code = row['error_code']
        if code in BLOCKING_ERRORS and not (row['reflection'] and code == 'processing'):
            return 'blocked'
        return None


def waiting_for_approval(row):
    return (row['status'] == 'retry' and row['last_error'] == 'approval_required'
            and row['approval_status'] == 'pending')


def interpret(row, stamp):
    """Recoverability does not imply permission to bypass FIFO or backoff."""
    status = row['status']
    marker = row['last_error'] == 'approval_required'
    approval = row['approval_status']
    running = status == 'running'
    valid_lease = running and bool(row['lease_token'] and row['lease_until'])
    active = valid_lease and row['lease_until'] > stamp
    recoverable = status in ('queued', 'retry') or (valid_lease and not active)
    # An orphaned approval or marker must never turn into permission to execute.
    return JobState(active, recoverable and not marker and approval is None, waiting_for_approval(row))


def owns_attempt(current, job, stamp):
    """Time, identity and attempt all matter. Business authorization is checked separately."""
    return (current is not None and current['status'] == 'running'
            and current['id'] == job['id'] and current['attempt'] == job['attempt']
            and current['lease_token'] == job['lease_token'] and bool(job['lease_token'])
            and current['lease_until'] > stamp and current['last_error'] != 'approval_required')
