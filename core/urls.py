
from django.urls import path, include
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', views.CustomLogoutView.as_view(), name='logout'),
    
    # Our custom role-based redirect and dashboards
    path('redirect/', views.role_redirect, name='role_redirect'),
    path('', views.student_dashboard, name='student_dashboard'),
    path('kd', views.keeper_dashboard, name='keeper_dashboard'),
    
    path('catalog/', views.book_catalog, name='book_catalog'),
    path('book/<int:book_id>/', views.book_detail, name='book_detail'),
    path('book/<int:book_id>/reserve/', views.reserve_book, name='reserve_book'),
    
    path('keeper/return/<int:record_id>/', views.process_return, name='process_return'),
]
