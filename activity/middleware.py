"""
Activity Middleware
Automatically logs login/logout and tracks request metadata.
"""

from django.utils.deprecation import MiddlewareMixin


class ActivityLogMiddleware(MiddlewareMixin):
    """Passthrough middleware — actual logging is done in views via ActivityLog.log()."""

    def process_request(self, request):
        # Store timestamp for potential use
        import time
        request._start_time = time.time()
        return None
