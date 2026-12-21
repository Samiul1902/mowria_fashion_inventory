import json
import csv
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponseBadRequest, HttpResponseForbidden, HttpResponse, Http404
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Sum, Q, Count, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from .models import Product, StockMovement, UserProfile, ActivityLog
from .forms import ProductForm


def _get_annotated_products():
    """Single-query Product queryset with pre-aggregated sold_quantity (eliminates N+1)."""
    return Product.objects.annotate(
        annotated_sold_quantity=Coalesce(
            Sum('movements__quantity', filter=Q(movements__movement_type='SALE')),
            Value(0),
        )
    )


def _compute_dashboard_kpis(all_products):
    """Compute dashboard KPIs and size distribution from a list of products."""
    total_active_skus = len(all_products)
    total_in_stock_units = sum(p.total_quantity for p in all_products)
    total_stock_value = sum(p.stock_value for p in all_products)
    total_potential_revenue = sum(p.potential_revenue for p in all_products)
    total_expected_profit = sum(p.expected_profit for p in all_products)
    low_stock_count = sum(1 for p in all_products if p.stock_status == 'Low Stock')
    out_of_stock_count = sum(1 for p in all_products if p.stock_status == 'Out of Stock')

    movement_agg = StockMovement.objects.aggregate(
        total_units_sold=Coalesce(Sum('quantity', filter=Q(movement_type='SALE')), Value(0)),
        total_sales_revenue=Coalesce(Sum('total_amount', filter=Q(movement_type='SALE')), Value(Decimal('0.00'))),
        total_units_returned=Coalesce(Sum('quantity', filter=Q(movement_type='RETURN')), Value(0)),
        total_return_amount=Coalesce(Sum('total_amount', filter=Q(movement_type='RETURN')), Value(Decimal('0.00'))),
    )

    total_units_sold = movement_agg['total_units_sold']
    total_sales_revenue = movement_agg['total_sales_revenue']
    total_units_returned = movement_agg['total_units_returned']
    total_return_amount = movement_agg['total_return_amount']
    net_sales_revenue = total_sales_revenue - total_return_amount

    overall_avg_margin = (
        round(((total_potential_revenue - total_stock_value) / total_potential_revenue) * 100, 1)
        if total_potential_revenue > Decimal('0.00') else 0.0
    )
    projected_roi = (
        round((total_expected_profit / total_stock_value) * 100, 1)
        if total_stock_value > Decimal('0.00') else 0.0
    )

    size_distribution = {
        's': sum(p.size_s for p in all_products),
        'm': sum(p.size_m for p in all_products),
        'l': sum(p.size_l for p in all_products),
        'xl': sum(p.size_xl for p in all_products),
        'xxl': sum(p.size_xxl for p in all_products),
    }

    kpis = {
        'total_active_skus': total_active_skus,
        'total_in_stock_units': total_in_stock_units,
        'total_units_sold': total_units_sold,
        'total_sales_revenue': total_sales_revenue,
        'total_units_returned': total_units_returned,
        'total_return_amount': total_return_amount,
        'net_sales_revenue': net_sales_revenue,
        'total_stock_value': total_stock_value,
        'total_potential_revenue': total_potential_revenue,
        'total_expected_profit': total_expected_profit,
        'low_stock_count': low_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'overall_avg_margin': overall_avg_margin,
        'projected_roi': projected_roi,
    }
    return kpis, size_distribution

def get_client_ip(request):
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')

def get_user_role_context(request):
    if not request.user.is_authenticated:
        return {
            'role': 'VIEWER',
            'role_label': 'Viewer (Guest)',
            'can_manage_products': False,
            'can_adjust_stock': False,
            'is_super_admin': False,
            'is_employee': False,
            'is_viewer': True,
        }

    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user, defaults={'role': UserProfile.ROLE_SUPER_ADMIN if user.is_superuser else UserProfile.ROLE_VIEWER})
    role = UserProfile.ROLE_SUPER_ADMIN if user.is_superuser else profile.role

    is_super_admin = user.is_superuser or (role == UserProfile.ROLE_SUPER_ADMIN)
    is_employee = not is_super_admin and (role == UserProfile.ROLE_EMPLOYEE)
    is_viewer = not is_super_admin and (role == UserProfile.ROLE_VIEWER)

    role_label = 'Super Admin' if is_super_admin else profile.get_role_display()
    display_name = f"{user.first_name} {user.last_name}".strip() or (user.username or user.email or 'Admin')

    return {
        'role': role,
        'role_label': role_label,
        'username': user.username,
        'email': user.email or user.username,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'display_name': display_name,
        'phone': profile.phone or '',
        'bio': profile.bio or '',
        'avatar_url': profile.avatar.url if profile.avatar else '',
        'can_manage_products': is_super_admin,
        'can_adjust_stock': is_super_admin or is_employee,
        'is_super_admin': is_super_admin,
        'is_employee': is_employee,
        'is_viewer': is_viewer,
    }

def log_activity(request, action, product=None, details=''):
    user = request.user if request.user.is_authenticated else None
    role_ctx = get_user_role_context(request)
    role_name = role_ctx['role_label']
    
    code = product.code if product else ''
    name = product.name if product else ''

    ActivityLog.objects.create(
        user=user,
        user_role=role_name,
        action=action,
        product_code=code,
        product_name=name,
        details=details,
        ip_address=get_client_ip(request)
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    error = None
    if request.method == 'POST':
        identifier = request.POST.get('email', '').strip()
        password = request.POST.get('password', '').strip()

        # Check by email or username
        username = identifier
        if '@' in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                username = matched_user.username

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            log_activity(request, 'USER_LOGIN', details=f"User {user.email or user.username} logged in successfully.")
            return redirect('dashboard')
        else:
            error = "Invalid credentials. Please verify your email and password."

    return render(request, 'inventory/login.html', {'error': error})


def logout_view(request):
    if request.user.is_authenticated:
        log_activity(request, 'USER_LOGOUT', details=f"User {request.user.email or request.user.username} logged out.")
        logout(request)
    return redirect('login_view')


def dashboard(request):
    # Enforce Login Gate: Modern sites show login first if not authenticated
    if not request.user.is_authenticated:
        return redirect('login_view')

    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    status = request.GET.get('status', '').strip()
    sort = request.GET.get('sort', 'newest').strip()

    # Single annotated DB query for all products (eliminates duplicate query & N+1 sold_quantity queries)
    all_products = list(_get_annotated_products())
    product_list = list(all_products)

    if query:
        q_lower = query.lower()
        product_list = [
            p for p in product_list
            if q_lower in (p.code or '').lower()
            or q_lower in (p.name or '').lower()
            or q_lower in (p.category or '').lower()
            or q_lower in (p.colour or '').lower()
        ]

    if category:
        product_list = [p for p in product_list if p.category == category]

    if status in ('In Stock', 'Low Stock', 'Out of Stock'):
        product_list = [p for p in product_list if p.stock_status == status]

    # Sorting
    if sort == 'price_asc':
        product_list.sort(key=lambda p: p.price)
    elif sort == 'price_desc':
        product_list.sort(key=lambda p: p.price, reverse=True)
    elif sort == 'quantity_asc':
        product_list.sort(key=lambda p: p.total_quantity)
    elif sort == 'quantity_desc':
        product_list.sort(key=lambda p: p.total_quantity, reverse=True)
    elif sort == 'sold_desc':
        product_list.sort(key=lambda p: p.sold_quantity, reverse=True)
    elif sort == 'name_asc':
        product_list.sort(key=lambda p: p.name.lower())
    else:
        product_list.sort(key=lambda p: p.created_at, reverse=True)

    # High-level KPIs & Analytics
    kpis, size_distribution_chart = _compute_dashboard_kpis(all_products)

    # Analytics: Category Valuation Breakdown (Only show active categories that exist in inventory)
    existing_product_cats = list(dict.fromkeys([p.category for p in all_products if p.category and p.category != 'Other']))
    other_prods = [p for p in all_products if p.category == 'Other']
    all_known_categories = list(dict.fromkeys(existing_product_cats))
    if other_prods:
        all_known_categories.append('Other')

    category_counts = []
    category_analytics = []

    for cat in all_known_categories:
        cat_prods = [p for p in all_products if p.category == cat]
        cat_count = len(cat_prods)
        cat_stock = sum(p.total_quantity for p in cat_prods)
        cat_val = sum(p.stock_value for p in cat_prods)

        category_counts.append({
            'name': cat,
            'count': cat_count
        })
        if cat_stock > 0 or cat_count > 0:
            category_analytics.append({
                'name': cat,
                'count': cat_count,
                'stock': cat_stock,
                'valuation': float(cat_val),
            })

    # Recent Transactions (Sales & Returns) for the Tracker
    recent_transactions = StockMovement.objects.filter(
        movement_type__in=['SALE', 'RETURN']
    ).select_related('product').order_by('-timestamp')[:30]

    # 14-Day Daily Sales & Returns Trend (Single DB query for Chart.js)
    today = timezone.localdate()
    start_day = today - timedelta(days=13)
    daily_rows = (
        StockMovement.objects.filter(
            movement_type__in=['SALE', 'RETURN'],
            timestamp__date__gte=start_day,
        )
        .annotate(day=TruncDate('timestamp'))
        .values('day', 'movement_type')
        .annotate(total=Coalesce(Sum('total_amount'), Value(Decimal('0.00'))))
    )
    daily_sales_map = {}
    daily_returns_map = {}
    for row in daily_rows:
        if row['movement_type'] == 'SALE':
            daily_sales_map[row['day']] = float(row['total'])
        elif row['movement_type'] == 'RETURN':
            daily_returns_map[row['day']] = float(row['total'])

    trend_labels = []
    trend_sales = []
    trend_returns = []
    for offset in range(14):
        d = start_day + timedelta(days=offset)
        trend_labels.append(d.strftime('%b %d'))
        trend_sales.append(round(daily_sales_map.get(d, 0.0), 2))
        trend_returns.append(round(daily_returns_map.get(d, 0.0), 2))

    chart_data = {
        'size_distribution': size_distribution_chart,
        'categories': [
            {'name': c['name'], 'valuation': round(c['valuation'], 2), 'stock': c['stock']}
            for c in category_analytics
        ],
        'sales_trend': {
            'labels': trend_labels,
            'sales': trend_sales,
            'returns': trend_returns,
        },
    }

    product_form = ProductForm()
    user_perm = get_user_role_context(request)
    recent_activities = ActivityLog.objects.all()[:10]

    context = {
        'products': product_list,
        'all_products_dropdown': all_products,
        'kpis': kpis,
        'size_distribution': size_distribution_chart,
        'category_analytics': category_analytics,
        'chart_data': chart_data,
        'categories': category_counts,
        'selected_category': category,
        'selected_status': status,
        'selected_sort': sort,
        'query': query,
        'product_form': product_form,
        'user_perm': user_perm,
        'recent_activities': recent_activities,
        'recent_transactions': recent_transactions,
    }
    return render(request, 'inventory/dashboard.html', context)


@require_POST
def product_create(request):
    user_perm = get_user_role_context(request)
    if not user_perm['can_manage_products']:
        return HttpResponseForbidden("Access Denied: Only Super Admin can create new apparel products.")

    form = ProductForm(request.POST, request.FILES)
    if form.is_valid():
        product = form.save()
        messages.success(request, f"Product SKU '{product.code}' created successfully!")
        log_activity(
            request, 
            'PRODUCT_CREATED', 
            product=product, 
            details=f"Created SKU {product.code} - {product.name} with initial stock of {product.total_quantity} units (Wholesale: ৳{product.unit_cost}, Retail: ৳{product.price})"
        )
    else:
        err_msg = "; ".join([f"{f}: {', '.join(errs)}" for f, errs in form.errors.items()])
        messages.error(request, f"Failed to save product: {err_msg}")
    return redirect('dashboard')


@require_POST
def product_update(request, pk):
    user_perm = get_user_role_context(request)
    if not user_perm['can_manage_products']:
        return HttpResponseForbidden("Access Denied: Only Super Admin can modify product details.")

    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST, request.FILES, instance=product)
    if form.is_valid():
        product = form.save()
        messages.success(request, f"Product SKU '{product.code}' updated successfully!")
        log_activity(
            request, 
            'PRODUCT_UPDATED', 
            product=product, 
            details=f"Updated product specs: '{product.name}' (Category: {product.category}, Retail: ৳{product.price}, Cost: ৳{product.unit_cost})"
        )
    else:
        err_msg = "; ".join([f"{f}: {', '.join(errs)}" for f, errs in form.errors.items()])
        messages.error(request, f"Failed to update product: {err_msg}")
    return redirect('dashboard')


@require_POST
def product_delete(request, pk):
    user_perm = get_user_role_context(request)
    if not user_perm['can_manage_products']:
        return HttpResponseForbidden("Access Denied: Only Super Admin can delete products.")

    product = get_object_or_404(Product, pk=pk)
    code = product.code
    name = product.name
    if product.photo:
        try:
            product.photo.delete(save=False)
        except Exception:
            pass
    product.delete()
    messages.success(request, f"Product '{name}' ({code}) has been deleted.")
    log_activity(
        request, 
        'PRODUCT_DELETED', 
        details=f"Permanently deleted SKU {code} - {name}"
    )
    return redirect('dashboard')


@require_POST
def adjust_size_stock(request, pk):
    user_perm = get_user_role_context(request)
    if not user_perm['can_adjust_stock']:
        return JsonResponse({
            'success': False,
            'error': 'Access Denied: Viewer accounts cannot edit stock. Please switch to Employee or Super Admin.'
        }, status=403)

    size = None
    delta = 0
    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body)
            size = str(data.get('size', '')).lower()
            delta = int(data.get('delta', 0))
        except (ValueError, TypeError, json.JSONDecodeError):
            return JsonResponse({'success': False, 'error': 'Invalid JSON payload.'}, status=400)
    else:
        size = request.POST.get('size', '').lower()
        try:
            delta = int(request.POST.get('delta', 0))
        except (ValueError, TypeError):
            return JsonResponse({'success': False, 'error': 'Invalid quantity delta.'}, status=400)

    valid_sizes = {'s': 'size_s', 'm': 'size_m', 'l': 'size_l', 'xl': 'size_xl', 'xxl': 'size_xxl'}
    if size not in valid_sizes:
        return JsonResponse({'success': False, 'error': f"Invalid size '{size}'."}, status=400)

    if delta == 0:
        return JsonResponse({'success': False, 'error': 'Delta must be non-zero.'}, status=400)

    field_name = valid_sizes[size]

    with transaction.atomic():
        try:
            product = Product.objects.select_for_update().get(pk=pk)
        except Product.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Product not found.'}, status=404)

        current_val = getattr(product, field_name)
        new_val = current_val + delta

        if new_val < 0:
            return JsonResponse({
                'success': False,
                'error': f'Stock count for size {size.upper()} cannot be negative.'
            }, status=400)

        setattr(product, field_name, new_val)
        product.save(update_fields=[field_name, 'updated_at'])

        if delta > 0:
            StockMovement.objects.create(
                product=product,
                movement_type='RESTOCK',
                size=size.upper(),
                quantity=abs(delta),
                unit_price=product.unit_cost,
                notes='Quick adjustment (+1 Restock)'
            )
            log_activity(
                request,
                'STOCK_RESTOCKED',
                product=product,
                details=f"Restocked +{delta} unit(s) of size {size.upper()}. New size stock: {new_val}"
            )
        elif delta < 0:
            StockMovement.objects.create(
                product=product,
                movement_type='SALE',
                size=size.upper(),
                quantity=abs(delta),
                unit_price=product.price,
                notes='Quick adjustment (-1 Sale)'
            )
            log_activity(
                request,
                'STOCK_SOLD',
                product=product,
                details=f"Recorded sale of {abs(delta)} unit(s) of size {size.upper()} at ৳{product.price}. Remaining: {new_val}"
            )

    # Recompute live dashboard KPIs & size distribution so top cards update without page reload
    all_products = list(_get_annotated_products())
    kpis, size_distribution = _compute_dashboard_kpis(all_products)

    return JsonResponse({
        'success': True,
        'product_id': product.pk,
        'size': size,
        'new_size_qty': new_val,
        'total_quantity': product.total_quantity,
        'stock_status': product.stock_status,
        'stock_value': float(product.stock_value),
        'potential_revenue': float(product.potential_revenue),
        'expected_profit': float(product.expected_profit),
        'sold_quantity': product.sold_quantity,
        'profit_margin': round(product.profit_margin, 1),
        'kpis': {
            'total_active_skus': kpis['total_active_skus'],
            'total_in_stock_units': kpis['total_in_stock_units'],
            'total_units_sold': kpis['total_units_sold'],
            'net_sales_revenue': float(kpis['net_sales_revenue']),
            'total_units_returned': kpis['total_units_returned'],
            'total_return_amount': float(kpis['total_return_amount']),
            'total_stock_value': float(kpis['total_stock_value']),
            'total_expected_profit': float(kpis['total_expected_profit']),
            'low_stock_count': kpis['low_stock_count'],
            'out_of_stock_count': kpis['out_of_stock_count'],
            'overall_avg_margin': kpis['overall_avg_margin'],
            'projected_roi': kpis['projected_roi'],
        },
        'size_distribution': size_distribution,
    })


@require_POST
def record_sale(request):
    user_perm = get_user_role_context(request)
    if not user_perm['can_adjust_stock']:
        return HttpResponseForbidden("Access Denied: You do not have permission to record sales.")

    product_id = request.POST.get('product_id')
    size = request.POST.get('size', '').lower()
    try:
        quantity = int(request.POST.get('quantity', 0))
    except (ValueError, TypeError):
        messages.error(request, "Invalid sale quantity. Please enter a whole number greater than 0.")
        return redirect('dashboard')

    custom_price_raw = (request.POST.get('unit_price') or '').strip()
    notes = request.POST.get('notes', '').strip()

    valid_sizes = {'s': 'size_s', 'm': 'size_m', 'l': 'size_l', 'xl': 'size_xl', 'xxl': 'size_xxl'}
    if size not in valid_sizes:
        messages.error(request, "Invalid garment size selected for sale.")
        return redirect('dashboard')

    if quantity <= 0:
        messages.error(request, "Sale quantity must be at least 1.")
        return redirect('dashboard')

    parsed_custom_price = None
    if custom_price_raw:
        try:
            parsed_custom_price = Decimal(custom_price_raw)
            if parsed_custom_price < Decimal('0.00'):
                messages.error(request, "Sale unit price cannot be negative.")
                return redirect('dashboard')
        except (InvalidOperation, ValueError):
            messages.error(request, f"Invalid sale price '{custom_price_raw}'. Please enter a valid number.")
            return redirect('dashboard')

    field_name = valid_sizes[size]

    with transaction.atomic():
        try:
            product = Product.objects.select_for_update().get(pk=product_id)
        except (Product.DoesNotExist, ValueError, TypeError):
            messages.error(request, "Selected product could not be found.")
            return redirect('dashboard')

        current_stock = getattr(product, field_name)
        if current_stock < quantity:
            messages.error(
                request,
                f"Insufficient stock for {product.code} (Size {size.upper()}): requested {quantity}, only {current_stock} available."
            )
            return redirect('dashboard')

        setattr(product, field_name, current_stock - quantity)
        product.save(update_fields=[field_name, 'updated_at'])

        unit_price = parsed_custom_price if parsed_custom_price is not None else product.price

        StockMovement.objects.create(
            product=product,
            movement_type='SALE',
            size=size.upper(),
            quantity=quantity,
            unit_price=unit_price,
            notes=notes or f"Customer Sale ({quantity}x {size.upper()})"
        )

        log_activity(
            request,
            'STOCK_SOLD',
            product=product,
            details=f"Recorded sale of {quantity} unit(s) of size {size.upper()} at ৳{unit_price}. Remaining stock for size: {getattr(product, field_name)}"
        )

    messages.success(request, f"Recorded sale: {quantity}× {product.code} ({size.upper()}) at ৳{unit_price}.")
    return redirect('dashboard')


@require_POST
def process_return(request):
    user_perm = get_user_role_context(request)
    if not user_perm['can_adjust_stock']:
        return HttpResponseForbidden("Access Denied: You do not have permission to process returns.")

    product_id = request.POST.get('product_id')
    size = request.POST.get('size', '').lower()
    try:
        quantity = int(request.POST.get('quantity', 0))
    except (ValueError, TypeError):
        messages.error(request, "Invalid return quantity. Please enter a whole number greater than 0.")
        return redirect('dashboard')

    refund_price_raw = (request.POST.get('refund_price') or '').strip()
    notes = request.POST.get('notes', '').strip()

    valid_sizes = {'s': 'size_s', 'm': 'size_m', 'l': 'size_l', 'xl': 'size_xl', 'xxl': 'size_xxl'}
    if size not in valid_sizes:
        messages.error(request, "Invalid garment size selected for return.")
        return redirect('dashboard')

    if quantity <= 0:
        messages.error(request, "Return quantity must be at least 1.")
        return redirect('dashboard')

    parsed_refund_price = None
    if refund_price_raw:
        try:
            parsed_refund_price = Decimal(refund_price_raw)
            if parsed_refund_price < Decimal('0.00'):
                messages.error(request, "Refund price cannot be negative.")
                return redirect('dashboard')
        except (InvalidOperation, ValueError):
            messages.error(request, f"Invalid refund price '{refund_price_raw}'. Please enter a valid number.")
            return redirect('dashboard')

    field_name = valid_sizes[size]

    with transaction.atomic():
        try:
            product = Product.objects.select_for_update().get(pk=product_id)
        except (Product.DoesNotExist, ValueError, TypeError):
            messages.error(request, "Selected product could not be found.")
            return redirect('dashboard')

        current_stock = getattr(product, field_name)
        setattr(product, field_name, current_stock + quantity)
        product.save(update_fields=[field_name, 'updated_at'])

        unit_price = parsed_refund_price if parsed_refund_price is not None else product.price

        StockMovement.objects.create(
            product=product,
            movement_type='RETURN',
            size=size.upper(),
            quantity=quantity,
            unit_price=unit_price,
            notes=notes or f"Customer Return ({quantity}x {size.upper()})"
        )

        log_activity(
            request,
            'STOCK_RESTOCKED',
            product=product,
            details=f"Processed customer return of {quantity} unit(s) of size {size.upper()} (Refunded ৳{unit_price}/unit). New stock: {getattr(product, field_name)}"
        )

    messages.success(request, f"Processed return: +{quantity}× {product.code} ({size.upper()}) restocked (৳{unit_price}/unit).")
    return redirect('dashboard')


@require_POST
def update_profile(request):
    if not request.user.is_authenticated:
        return redirect('login_view')

    user = request.user
    first_name = request.POST.get('first_name', '').strip()
    last_name = request.POST.get('last_name', '').strip()
    phone = request.POST.get('phone', '').strip()
    bio = request.POST.get('bio', '').strip()
    new_password = request.POST.get('new_password', '').strip()

    user.first_name = first_name
    user.last_name = last_name
    if new_password:
        user.set_password(new_password)
    user.save()

    profile, _ = UserProfile.objects.get_or_create(user=user)
    profile.phone = phone
    profile.bio = bio
    if 'avatar' in request.FILES:
        profile.avatar = request.FILES['avatar']
    profile.save()

    # Re-login user if password was updated
    if new_password:
        login(request, user)

    log_activity(request, 'PRODUCT_UPDATED', details=f"User {user.email or user.username} updated their profile settings.")
    return redirect('dashboard')


def export_inventory_csv(request):
    if not request.user.is_authenticated:
        return redirect('login_view')
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="Mowria_Fashion_Inventory.csv"'

    writer = csv.writer(response)
    writer.writerow([
        'SKU Code', 'Name', 'Category', 'Colour',
        'Unit Cost (BDT)', 'Retail Price (BDT)',
        'Size S', 'Size M', 'Size L', 'Size XL', 'Size 2XL',
        'Total Quantity', 'Stock Valuation (BDT)', 'Potential Revenue (BDT)',
        'Expected Profit (BDT)', 'Margin %', 'Units Sold', 'Stock Status'
    ])

    for p in _get_annotated_products():
        writer.writerow([
            p.code, p.name, p.category, p.colour or '',
            p.unit_cost, p.price,
            p.size_s, p.size_m, p.size_l, p.size_xl, p.size_xxl,
            p.total_quantity, p.stock_value, p.potential_revenue,
            p.expected_profit, round(p.profit_margin, 1), p.sold_quantity, p.stock_status
        ])

    return response


def activity_log_view(request):
    if not request.user.is_authenticated:
        return redirect('login_view')
    logs = ActivityLog.objects.all()[:150]
    user_perm = get_user_role_context(request)
    return render(request, 'inventory/activity_log.html', {
        'logs': logs,
        'user_perm': user_perm
    })


def sales_tracker_view(request):
    if not request.user.is_authenticated:
        return redirect('login_view')

    user_perm = get_user_role_context(request)
    filter_type = request.GET.get('type', '').strip().upper()
    
    movements_qs = StockMovement.objects.filter(
        movement_type__in=['SALE', 'RETURN']
    ).select_related('product')

    if filter_type in ['SALE', 'RETURN']:
        movements_qs = movements_qs.filter(movement_type=filter_type)

    transactions = movements_qs.order_by('-timestamp')[:200]

    # Analytics metrics for the tracker page
    sales_qs = StockMovement.objects.filter(movement_type='SALE')
    return_qs = StockMovement.objects.filter(movement_type='RETURN')

    total_units_sold = sales_qs.aggregate(total=Sum('quantity'))['total'] or 0
    total_sales_revenue = sales_qs.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    total_units_returned = return_qs.aggregate(total=Sum('quantity'))['total'] or 0
    total_return_amount = return_qs.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    net_sales_revenue = total_sales_revenue - total_return_amount

    return render(request, 'inventory/sales_tracker.html', {
        'transactions': transactions,
        'user_perm': user_perm,
        'filter_type': filter_type,
        'total_units_sold': total_units_sold,
        'total_sales_revenue': total_sales_revenue,
        'total_units_returned': total_units_returned,
        'total_return_amount': total_return_amount,
        'net_sales_revenue': net_sales_revenue,
    })


def generate_sku_api(request):
    """
    Returns an auto-generated SKU based on Category and Colour query parameters.
    Supports custom_category if Category is 'Other'.
    """
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Unauthorized'}, status=401)
    
    category = request.GET.get('category', 'T-Shirt').strip()
    custom_category = request.GET.get('custom_category', '').strip()
    if category == 'Other' and custom_category:
        category = custom_category

    colour = request.GET.get('colour', '').strip()
    sku = Product.generate_sku(category=category, colour=colour)
    return JsonResponse({'sku': sku})

