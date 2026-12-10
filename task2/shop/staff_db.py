from .database import order_transaction


def remove_order(order_id, item_id=None):
    with order_transaction() as connection:
        if not connection.execute('SELECT 1 FROM Orders WHERE order_id = ?', (order_id,)).fetchone():
            raise ValueError('Этот заказ уже удалён.')

        if item_id is None:
            items = connection.execute(
                'SELECT stock_item_id, quantity FROM OrderItems WHERE order_id = ?', (order_id,),
            ).fetchall()
        else:
            items = connection.execute(
                'SELECT stock_item_id, quantity FROM OrderItems WHERE order_id = ? AND order_item_id = ?',
                (order_id, item_id),
            ).fetchall()
            if not items:
                raise ValueError('Эта позиция уже удалена.')

        for item in items:
            connection.execute(
                'UPDATE StockItems SET available_quantity = available_quantity + ? WHERE stock_item_id = ?',
                (item['quantity'], item['stock_item_id']),
            )
        if item_id is not None:
            connection.execute(
                'DELETE FROM OrderItems WHERE order_id = ? AND order_item_id = ?', (order_id, item_id),
            )
            if connection.execute('SELECT 1 FROM OrderItems WHERE order_id = ?', (order_id,)).fetchone():
                return False

        connection.execute('DELETE FROM Orders WHERE order_id = ?', (order_id,))
        return True
