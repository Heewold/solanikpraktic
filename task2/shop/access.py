from functools import wraps

from django.http import HttpResponseForbidden
from django.shortcuts import redirect

from .models import User


ADMINISTRATOR = 1
MANAGER = 2
CUSTOMER = 3
STAFF = (ADMINISTRATOR, MANAGER)


def current_user(request):
    if not hasattr(request, 'shop_user'):
        account_id = request.session.get('account_id')
        request.shop_user = User.objects.filter(pk=account_id).first() if account_id else None
    return request.shop_user


def account_context(request):
    account = current_user(request)
    if not account:
        return {'current_user': None, 'full_name': ''}
    parts = (account.last_name, account.first_name, account.patronymic)
    return {
        'current_user': account,
        'full_name': ' '.join(filter(None, parts)),
        'is_staff': account.role_id in STAFF,
        'is_administrator': account.role_id == ADMINISTRATOR,
    }


def account_required(view=None, *, roles=()):
    def decorate(handler):
        @wraps(handler)
        def guarded(request, *args, **kwargs):
            account = current_user(request)
            if not account:
                return redirect('login')
            if roles and account.role_id not in roles:
                return HttpResponseForbidden('У вашей роли нет доступа к этой странице.')
            return handler(request, *args, **kwargs)

        return guarded

    return decorate(view) if view is not None else decorate
