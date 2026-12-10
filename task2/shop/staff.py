from sqlite3 import OperationalError

from django.forms import DateField, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .access import ADMINISTRATOR, CUSTOMER, STAFF, account_required
from .models import Order, OrderItem, User
from .staff_db import remove_order
from .views import place_order, positive_integer, render_cart


@account_required(roles=STAFF)
@require_safe
def order_list(request):
    orders = Order.objects.select_related('user').order_by('-order_date', '-order_id')
    return render(request, 'order_list.html', {'orders': orders})


def render_order(request, order, error='', status=200):
    items = order.orderitem_set.select_related(
        'stock_item__product__manufacturer', 'stock_item__variant',
    ).order_by('order_item_id')
    lines = [{'item': item, 'subtotal': item.quantity * item.unit_price} for item in items]
    return render(request, 'order_detail.html', {
        'order': order,
        'lines': lines,
        'total': sum(line['subtotal'] for line in lines),
        'error': error,
    }, status=status)


@account_required(roles=STAFF)
@require_safe
def order_detail(request, order_id):
    order = get_object_or_404(Order.objects.select_related('user'), pk=order_id)
    return render_order(request, order)


@account_required(roles=STAFF)
@require_POST
def confirm_for_client(request):
    try:
        client_id = positive_integer(request.POST.get('client_id', ''))
    except ValueError:
        return render_cart(request, 'Выберите клиента из списка.', status=400)
    if not User.objects.filter(pk=client_id, role_id=CUSTOMER).exists():
        return render_cart(request, 'Клиент не найден. Выберите клиента из списка.', status=400)
    return place_order(request, client_id)


@account_required(roles=(ADMINISTRATOR,))
@require_POST
def change_date(request, order_id):
    order = get_object_or_404(Order.objects.select_related('user'), pk=order_id)
    try:
        selected = DateField(input_formats=['%Y-%m-%d']).clean(request.POST.get('date'))
    except ValidationError:
        return render_order(request, order, 'Введите корректную дату заказа.', status=400)
    if not Order.objects.filter(pk=order_id).update(order_date=selected.isoformat()):
        return render_order(request, order, 'Заказ уже удалён. Вернитесь к списку заказов.', status=409)
    return redirect('order_detail', order_id=order_id)


def confirm_delete(request, order, item=None):
    context = {'order': order, 'item': item}
    if request.method == 'GET':
        return render(request, 'confirm_delete.html', context)
    try:
        removed_order = remove_order(order.pk, item.pk if item else None)
    except ValueError as error:
        context['error'] = str(error)
        return render(request, 'confirm_delete.html', context, status=409)
    except OperationalError:
        context['error'] = 'База недоступна. Попробуйте подтвердить удаление ещё раз.'
        return render(request, 'confirm_delete.html', context, status=503)
    if removed_order:
        return redirect('order_list')
    return redirect('order_detail', order_id=order.pk)


@account_required(roles=STAFF)
@require_http_methods(['GET', 'POST'])
def delete_order_view(request, order_id):
    return confirm_delete(request, get_object_or_404(Order, pk=order_id))


@account_required(roles=(ADMINISTRATOR,))
@require_http_methods(['GET', 'POST'])
def delete_item_view(request, order_id, item_id):
    item = get_object_or_404(
        OrderItem.objects.select_related('order', 'stock_item__product', 'stock_item__variant'),
        pk=item_id, order_id=order_id,
    )
    return confirm_delete(request, item.order, item)
