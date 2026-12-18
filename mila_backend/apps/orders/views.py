from django.http import JsonResponse


def ping(request):
    return JsonResponse({"app": "orders", "status": "ok"})