from django.http import JsonResponse


class HealthCheckMiddleware:
    """
    Answer /health/ before host validation and HTTPS redirects run.

    Render's health checker and uptime monitors may call the service with a
    Host header that is not in ALLOWED_HOSTS; they should still get a 200.
    Everything else goes through the normal middleware stack untouched.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == '/health/' and request.method in ('GET', 'HEAD'):
            return JsonResponse({'status': 'ok'})
        return self.get_response(request)
