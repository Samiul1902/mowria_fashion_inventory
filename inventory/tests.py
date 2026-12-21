import json
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from inventory.models import Product, StockMovement, UserProfile
from inventory.forms import ProductForm


class InventoryCoreTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username='admin_test',
            email='admin_test@mowriafashion.com',
            password='testpassword123',
        )
        UserProfile.objects.get_or_create(
            user=self.admin_user,
            defaults={'role': UserProfile.ROLE_SUPER_ADMIN},
        )
        self.product = Product.objects.create(
            code='MFB-TSH-NAV-001',
            name='Classic Navy Tee',
            category='T-Shirt',
            colour='Navy',
            unit_cost=Decimal('350.00'),
            price=Decimal('650.00'),
            size_s=2,
            size_m=5,
            size_l=3,
        )

    def test_login_page_loads(self):
        response = self.client.get('/login/')
        self.assertEqual(response.status_code, 200)

    def test_dashboard_requires_login(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response.url)

    def test_favicon_routes_redirect(self):
        self.assertEqual(self.client.get('/favicon.ico').status_code, 301)
        self.assertEqual(self.client.get('/favicon.png').status_code, 301)

    def test_sku_generation_for_standard_and_custom_categories(self):
        sku_tshirt = Product.generate_sku('T-Shirt', 'Navy')
        self.assertEqual(sku_tshirt, 'MFB-TSH-NAV-002')

        sku_custom = Product.generate_sku('Panjabi', 'Black')
        self.assertTrue(sku_custom.startswith('MFB-PAN-'))
        self.assertTrue(sku_custom.endswith('-001'))

    def test_product_form_populates_category_choices_with_other(self):
        Product.objects.create(
            code='MFB-KAT-MAR-001',
            name='Katua Test',
            category='Katua',
            colour='Maroon',
            price=1200,
        )
        form = ProductForm()
        choice_values = [val for val, _ in form.fields['category'].widget.choices]
        self.assertIn('Katua', choice_values)
        self.assertIn('Other', choice_values)
        self.assertEqual(choice_values.count('Katua'), 1)

    def test_adjust_size_stock_returns_live_kpis_and_blocks_negative(self):
        self.client.force_login(self.admin_user)

        # Decrement size M by 1 (sale)
        res = self.client.post(
            f'/product/{self.product.pk}/adjust-size/',
            data=json.dumps({'size': 'm', 'delta': -1}),
            content_type='application/json',
        )
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertTrue(payload['success'])
        self.assertEqual(payload['new_size_qty'], 4)
        self.assertIn('kpis', payload)
        self.assertIn('size_distribution', payload)
        self.assertEqual(payload['kpis']['total_in_stock_units'], 9)
        self.assertEqual(payload['kpis']['total_units_sold'], 1)
        self.assertEqual(payload['size_distribution']['m'], 4)

        # Attempt to decrement size XL (0) below 0 -> 400 error
        res_neg = self.client.post(
            f'/product/{self.product.pk}/adjust-size/',
            data=json.dumps({'size': 'xl', 'delta': -1}),
            content_type='application/json',
        )
        self.assertEqual(res_neg.status_code, 400)
        self.assertFalse(res_neg.json()['success'])

    def test_record_sale_validation_prevents_oversell_and_invalid_price(self):
        self.client.force_login(self.admin_user)

        # Overselling size S (only 2 in stock)
        res = self.client.post('/sales/record/', {
            'product_id': self.product.pk,
            'size': 's',
            'quantity': '10',
            'unit_price': '650',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        msgs = [str(m) for m in res.context['messages']]
        self.assertTrue(any('Insufficient stock' in m for m in msgs))

        # Invalid Decimal price should not 500
        res_bad_price = self.client.post('/sales/record/', {
            'product_id': self.product.pk,
            'size': 's',
            'quantity': '1',
            'unit_price': 'not-a-number',
        }, follow=True)
        self.assertEqual(res_bad_price.status_code, 200)
        msgs = [str(m) for m in res_bad_price.context['messages']]
        self.assertTrue(any('Invalid sale price' in m for m in msgs))

    def test_process_return_restocks_and_validates_price(self):
        self.client.force_login(self.admin_user)

        res = self.client.post('/returns/process/', {
            'product_id': self.product.pk,
            'size': 's',
            'quantity': '2',
            'refund_price': '600',
            'notes': 'Size exchange',
        }, follow=True)
        self.assertEqual(res.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.size_s, 4)
        self.assertTrue(StockMovement.objects.filter(product=self.product, movement_type='RETURN').exists())

    def test_pwa_routes_serve_manifest_and_service_worker(self):
        self.assertEqual(self.client.get('/manifest.json').status_code, 301)
        sw_res = self.client.get('/sw.js')
        self.assertEqual(sw_res.status_code, 200)
        self.assertIn('javascript', sw_res['Content-Type'])
        self.assertEqual(sw_res['Service-Worker-Allowed'], '/')

    def test_dashboard_includes_14_day_chart_data(self):
        self.client.force_login(self.admin_user)
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        chart_data = res.context['chart_data']
        self.assertEqual(len(chart_data['sales_trend']['labels']), 14)
        self.assertEqual(chart_data['size_distribution']['m'], 5)
        self.assertContains(res, 'mfb-chart-data')
