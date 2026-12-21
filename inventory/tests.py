from django.test import TestCase
from inventory.models import Product
from inventory.forms import ProductForm


class InventoryCoreTests(TestCase):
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
        self.assertEqual(sku_tshirt, 'MFB-TSH-NAV-001')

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
