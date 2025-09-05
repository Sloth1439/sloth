import time
import threading
from functools import wraps
from collections import defaultdict, deque
from flask import request, jsonify
from config import Config

class RateLimiter:
    """Simple rate limiter using sliding window approach."""
    
    def __init__(self):
        self.requests = defaultdict(deque)
        self.lock = threading.RLock()
        self.last_cleanup = time.time()
    
    def _get_client_ip(self) -> str:
        """Get client IP address from request."""
        # Check for forwarded IP (behind proxy)
        forwarded_for = request.environ.get('HTTP_X_FORWARDED_FOR')
        if forwarded_for:
            return forwarded_for.split(',')[0].strip()
        
        # Check other headers
        real_ip = request.environ.get('HTTP_X_REAL_IP')
        if real_ip:
            return real_ip.strip()
        
        # Fallback to remote address
        return request.remote_addr or 'unknown'
    
    def _cleanup_old_requests(self):
        """Remove old request records to prevent memory leaks."""
        now = time.time()
        
        # Only cleanup periodically to avoid overhead
        if now - self.last_cleanup < 60:  # Cleanup every minute
            return
        
        cutoff_time = now - 3600  # 1 hour
        with self.lock:
            for ip in list(self.requests.keys()):
                # Remove old timestamps
                while self.requests[ip] and self.requests[ip][0] < cutoff_time:
                    self.requests[ip].popleft()
                
                # Remove empty entries
                if not self.requests[ip]:
                    del self.requests[ip]
        
        self.last_cleanup = now
    
    def is_allowed(self, ip_address: str) -> tuple[bool, str, dict]:
        """
        Check if request is allowed based on rate limits.
        
        Args:
            ip_address: Client IP address
            
        Returns:
            Tuple of (is_allowed, message, stats)
        """
        self._cleanup_old_requests()
        
        now = time.time()
        with self.lock:
            ip_requests = self.requests[ip_address]
            
            # Check minute rate limit
            minute_ago = now - 60
            recent_count = sum(1 for t in ip_requests if t > minute_ago)
            
            if recent_count >= Config.RATE_LIMIT_PER_MINUTE:
                stats = {
                    'requests_last_minute': recent_count,
                    'requests_last_hour': len(ip_requests),
                    'limit_minute': Config.RATE_LIMIT_PER_MINUTE,
                    'limit_hour': Config.RATE_LIMIT_PER_HOUR
                }
                return False, f"Rate limit exceeded: {recent_count} requests in last minute", stats
            
            # Check hour rate limit
            if len(ip_requests) >= Config.RATE_LIMIT_PER_HOUR:
                stats = {
                    'requests_last_minute': recent_count,
                    'requests_last_hour': len(ip_requests),
                    'limit_minute': Config.RATE_LIMIT_PER_MINUTE,
                    'limit_hour': Config.RATE_LIMIT_PER_HOUR
                }
                return False, f"Rate limit exceeded: {len(ip_requests)} requests in last hour", stats
            
            # Record this request
            ip_requests.append(now)
            
            stats = {
                'requests_last_minute': recent_count + 1,
                'requests_last_hour': len(ip_requests),
                'limit_minute': Config.RATE_LIMIT_PER_MINUTE,
                'limit_hour': Config.RATE_LIMIT_PER_HOUR
            }
            
            return True, "OK", stats
    
    def get_stats(self) -> dict:
        """Get rate limiter statistics."""
        with self.lock:
            total_ips = len(self.requests)
            total_requests = sum(len(deque_obj) for deque_obj in self.requests.values())
            
            return {
                'total_tracked_ips': total_ips,
                'total_recent_requests': total_requests,
                'limits': {
                    'per_minute': Config.RATE_LIMIT_PER_MINUTE,
                    'per_hour': Config.RATE_LIMIT_PER_HOUR
                }
            }

# Global rate limiter instance
rate_limiter = RateLimiter()

def require_rate_limit(f):
    """Decorator to apply rate limiting to routes."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        client_ip = rate_limiter._get_client_ip()
        allowed, message, stats = rate_limiter.is_allowed(client_ip)
        
        if not allowed:
            response = jsonify({
                'error': 'Rate limit exceeded. Please slow down.',
                'details': message,
                'rate_limit_info': stats
            })
            response.status_code = 429
            
            # Add rate limit headers
            response.headers['X-RateLimit-Limit-Minute'] = str(Config.RATE_LIMIT_PER_MINUTE)
            response.headers['X-RateLimit-Limit-Hour'] = str(Config.RATE_LIMIT_PER_HOUR)
            response.headers['X-RateLimit-Remaining-Minute'] = str(
                max(0, Config.RATE_LIMIT_PER_MINUTE - stats['requests_last_minute'])
            )
            response.headers['X-RateLimit-Remaining-Hour'] = str(
                max(0, Config.RATE_LIMIT_PER_HOUR - stats['requests_last_hour'])
            )
            response.headers['Retry-After'] = '60'  # Retry after 60 seconds
            
            return response
        
        # Add rate limit info to successful responses
        response = f(*args, **kwargs)
        if hasattr(response, 'headers'):
            response.headers['X-RateLimit-Limit-Minute'] = str(Config.RATE_LIMIT_PER_MINUTE)
            response.headers['X-RateLimit-Remaining-Minute'] = str(
                max(0, Config.RATE_LIMIT_PER_MINUTE - stats['requests_last_minute'])
            )
        
        return response
    
    wrapper.__name__ = f.__name__
    return wrapper