from secrets import token_urlsafe
from sqlite3 import OperationalError

from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .access import CUSTOMER, STAFF, account_required, current_user
from .database import create_order
from .models import Category, Product, StockItem, User


def main_view(request):
    products = (
        Product.objects.select_related('manufacturer', 'subcategory__category')
        .prefetch_related('stockitem_set')
        .order_by('product_id')
    )
    query = ''
    category = ''
    sort = ''
    if current_user(request):
        query = request.GET.get('q', '').strip()[:100]
        category = request.GET.get('category', '')
        if category.isascii() and category.isdecimal() and len(category) <= 9:
            products = products.filter(subcategory__category_id=int(category))
        else:
            category = ''
        if query:
            needle = query.casefold()
            products = [
                product for product in products
                if needle in product.product_name.casefold()
                or needle in (product.description or '').casefold()
            ]
        sort = request.GET.get('sort', '')
        if sort in ('asc', 'desc'):
            products = sorted(products, key=lambda product: product.price, reverse=sort == 'desc')
        if request.GET.get('fragment') == '1':
            response = render(request, '_catalog.html', {'products': products})
            response['X-Catalog-Fragment'] = '1'
            return response

    return render(request, 'main.html', {
        'products': products,
        'categories': Category.objects.order_by('category_name'),
        'query': query,
        'category': category,
        'sort': sort,
    })


@require_http_methods(['GET', 'POST'])
def login_view(request):
    if current_user(request):
        return redirect('main')
    if request.method == 'GET':
        return render(request, 'login.html')

    login = request.POST.get('login', '').strip()[:100]
    account = User.objects.filter(login__iexact=login).first()
    if not account:
        return render(request, 'login.html', {
            'login': login,
            'error': 'Логин не найден. Проверьте написание и попробуйте ещё раз.',
        }, status=400)

    request.session.cycle_key()
    request.session['account_id'] = account.pk
    return redirect('main')


@require_POST
def logout_view(request):
    request.session.flush()
    return redirect('main')


def cart_items(request):
    return request.session.get('cart', {})


def save_cart(request, items):
    request.session['cart'] = items
    request.session['checkout_token'] = token_urlsafe(24)


def positive_integer(value):
    if value.isascii() and value.isdecimal() and 0 < len(value) <= 9:
        number = int(value)
        if number > 0:
            return number
    raise ValueError('Введите положительное целое число.')


@account_required
@require_http_methods(['GET', 'POST'])
def product_view(request, product_id):
    product = get_object_or_404(
        Product.objects.select_related('manufacturer', 'subcategory__category'),
        pk=product_id,
    )
    stock_items = list(product.stockitem_set.select_related('variant').order_by('stock_item_id'))
    context = {
        'product': product,
        'stock_items': stock_items,
        'has_stock': any(stock.available_quantity > 0 for stock in stock_items),
    }
    if request.method == 'GET':
        return render(request, 'product.html', context)

    try:
        stock_id = positive_integer(request.POST.get('stock_id', ''))
        quantity = positive_integer(request.POST.get('quantity', ''))
        stock = next((item for item in stock_items if item.pk == stock_id), None)
        if stock is None:
            raise ValueError('Выберите исполнение этого товара.')
        items = cart_items(request)
        new_quantity = items.get(str(stock_id), 0) + quantity
        if new_quantity > stock.available_quantity:
            raise ValueError(f'Доступно {stock.available_quantity} шт. Уменьшите количество с учётом корзины.')
        items[str(stock_id)] = new_quantity
        save_cart(request, items)
    except ValueError as error:
        context['error'] = str(error)
        return render(request, 'product.html', context, status=400)
    return redirect('cart')


def render_cart(request, error='', status=200):
    items = cart_items(request)
    stock_items = (
        StockItem.objects.filter(pk__in=items)
        .select_related('variant', 'product', 'product__manufacturer')
        .order_by('stock_item_id')
    )
    lines = []
    for stock in stock_items:
        quantity = items[str(stock.pk)]
        price = stock.product.price
        lines.append({'stock': stock, 'quantity': quantity, 'price': price, 'subtotal': price * quantity})
    staff_checkout = current_user(request).role_id in STAFF
    template = 'staff_cart.html' if staff_checkout else 'cart.html'
    clients = User.objects.filter(role_id=CUSTOMER).order_by('last_name', 'first_name', 'user_id') if staff_checkout else []
    return render(request, template, {
        'lines': lines,
        'total': sum(line['subtotal'] for line in lines),
        'error': error,
        'clients': clients,
    }, status=status)


@account_required
@require_http_methods(['GET', 'POST'])
def cart_view(request):
    if request.method == 'GET':
        return render_cart(request)

    action = request.POST.get('action')
    if action == 'clear':
        request.session.pop('cart', None)
        request.session.pop('checkout_token', None)
        return redirect('cart')

    items = cart_items(request)
    stock_key = request.POST.get('stock_id', '')
    if stock_key not in items:
        return render_cart(request, 'Позиция не найдена в корзине.', status=400)
    if action == 'remove':
        del items[stock_key]
    elif action == 'update':
        try:
            quantity = positive_integer(request.POST.get('quantity', ''))
            stock = StockItem.objects.filter(pk=stock_key).first()
            if not stock or quantity > stock.available_quantity:
                raise ValueError('Проверьте доступный остаток и уменьшите количество.')
        except ValueError as error:
            return render_cart(request, str(error), status=400)
        items[stock_key] = quantity
    else:
        return render_cart(request, 'Выберите действие для позиции.', status=400)

    save_cart(request, items)
    return redirect('cart')


def place_order(request, user_id):
    items = [(int(key), count) for key, count in cart_items(request).items()]
    token = request.session.get('checkout_token')
    if not token:
        return render_cart(request, 'Добавьте в заказ хотя бы один товар.', status=400)
    try:
        order_id = create_order(user_id, items, token)
    except ValueError as error:
        return render_cart(request, str(error), status=400)
    except OperationalError:
        return render_cart(request, 'База недоступна. Попробуйте подтвердить заказ ещё раз.', status=503)
    request.session.pop('cart', None)
    request.session.pop('checkout_token', None)
    request.session['placed_order'] = order_id
    return redirect('placed')


@account_required(roles=(CUSTOMER,))
@require_POST
def confirm_view(request):
    return place_order(request, current_user(request).pk)


@account_required
def placed_view(request):
    order_id = request.session.get('placed_order')
    if not order_id:
        return redirect('main')
    return render(request, 'placed.html', {'order_id': order_id})
