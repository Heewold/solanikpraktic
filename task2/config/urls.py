from django.urls import path
from shop import staff, views

urlpatterns = [
    path('', views.main_view, name='main'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('products/<int:product_id>/', views.product_view, name='product'),
    path('cart/', views.cart_view, name='cart'),
    path('cart/confirm/', views.confirm_view, name='confirm'),
    path('order/placed/', views.placed_view, name='placed'),
    path('orders/', staff.order_list, name='order_list'),
    path('orders/confirm/', staff.confirm_for_client, name='confirm_for_client'),
    path('orders/<int:order_id>/', staff.order_detail, name='order_detail'),
    path('orders/<int:order_id>/date/', staff.change_date, name='change_date'),
    path('orders/<int:order_id>/delete/', staff.delete_order_view, name='delete_order'),
    path('orders/<int:order_id>/items/<int:item_id>/delete/', staff.delete_item_view, name='delete_order_item'),
]
