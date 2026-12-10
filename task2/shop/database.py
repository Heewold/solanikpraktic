import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


FOLDER = Path(__file__).resolve().parent.parent
DATABASE = FOLDER / 'local.sqlite3'
RESOURCES = FOLDER / 'static'
ORDER_DATE = date(2027, 6, 1)
MONTH_START = date(2027, 5, 1)


def calculate_price(base_price, ordered_last_month):
    price = Decimal(str(base_price))
    if not ordered_last_month:
        price *= Decimal('0.75')
    return price.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


@contextmanager
def order_transaction(db_path=DATABASE):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + '?mode=rw', uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        # Остаток проверяется и меняется под одной блокировкой записи.
        with connection:
            connection.execute('BEGIN IMMEDIATE')
            yield connection


def create_order(user_id, items, checkout_token, db_path=DATABASE):
    if not items:
        raise ValueError('Добавьте в заказ хотя бы один товар.')

    quantities = {}
    for stock_id, quantity in items:
        if type(stock_id) is not int or type(quantity) is not int or quantity <= 0:
            raise ValueError('Укажите товар и положительное целое количество.')
        quantities[stock_id] = quantities.get(stock_id, 0) + quantity

    with order_transaction(db_path) as connection:
        previous = connection.execute(
            '''
            SELECT o.order_id, o.user_id
            FROM CheckoutTokens AS t LEFT JOIN Orders AS o ON o.order_id = t.order_id
            WHERE t.token = ?
            ''',
            (checkout_token,),
        ).fetchone()
        if previous is not None:
            if previous['user_id'] == user_id:
                return previous['order_id']
            raise ValueError('Этот заказ уже был подтверждён.')

        if not connection.execute('SELECT 1 FROM Users WHERE user_id = ?', (user_id,)).fetchone():
            raise ValueError('Пользователь не найден.')

        order_id = connection.execute(
            'INSERT INTO Orders (order_date, user_id) VALUES (?, ?)',
            (ORDER_DATE.isoformat(), user_id),
        ).lastrowid

        for stock_id, quantity in quantities.items():
            stock = connection.execute(
                '''
                SELECT p.product_name, p.base_price, s.available_quantity,
                       EXISTS (
                           SELECT 1
                           FROM OrderItems AS oi
                           JOIN Orders AS o ON o.order_id = oi.order_id
                           JOIN StockItems AS previous_stock ON previous_stock.stock_item_id = oi.stock_item_id
                           WHERE previous_stock.product_id = p.product_id
                             AND o.order_date >= ? AND o.order_date < ?
                       ) AS ordered_last_month
                FROM StockItems AS s
                JOIN Products AS p ON p.product_id = s.product_id
                WHERE s.stock_item_id = ?
                ''',
                (MONTH_START.isoformat(), ORDER_DATE.isoformat(), stock_id),
            ).fetchone()
            if stock is None:
                raise ValueError('Одно из исполнений больше не доступно. Удалите его из заказа.')
            if quantity > stock['available_quantity']:
                raise ValueError(
                    f'«{stock["product_name"]}» осталось {stock["available_quantity"]} шт. '
                    'Уменьшите количество или удалите позицию.'
                )

            price = calculate_price(stock['base_price'], stock['ordered_last_month'])
            connection.execute(
                'INSERT INTO OrderItems (order_id, stock_item_id, quantity, unit_price) VALUES (?, ?, ?, ?)',
                (order_id, stock_id, quantity, str(price)),
            )
            connection.execute(
                'UPDATE StockItems SET available_quantity = available_quantity - ? WHERE stock_item_id = ?',
                (quantity, stock_id),
            )
        connection.execute(
            'INSERT INTO CheckoutTokens (token, order_id) VALUES (?, ?)', (checkout_token, order_id),
        )
    return order_id
