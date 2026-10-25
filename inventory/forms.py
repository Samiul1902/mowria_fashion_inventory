from django import forms
from .models import Product

input_base_cls = (
    "w-full px-3 py-2 rounded-xl text-sm font-medium transition duration-200 "
    "bg-white dark:bg-slate-900 "
    "border border-slate-300 dark:border-slate-700 "
    "text-slate-800 dark:text-slate-100 "
    "placeholder-slate-400 dark:placeholder-slate-500 "
    "focus:outline-none focus:ring-2 focus:ring-blue-500/50 focus:border-blue-500"
)

size_input_cls = (
    "w-full px-2 py-2 rounded-lg text-center text-sm font-bold transition duration-200 "
    "bg-white dark:bg-slate-900 "
    "border border-slate-300 dark:border-slate-700 "
    "text-slate-800 dark:text-slate-100 "
    "focus:outline-none focus:ring-2 focus:ring-blue-500/50 focus:border-blue-500"
)

chart_input_cls = (
    "w-full px-1.5 py-1 rounded text-center text-xs font-semibold "
    "bg-white dark:bg-slate-900 "
    "border border-slate-300 dark:border-slate-700 "
    "text-slate-800 dark:text-slate-100 "
    "placeholder-slate-400 dark:placeholder-slate-500 "
    "focus:outline-none focus:ring-1 focus:ring-blue-500"
)

class ProductForm(forms.ModelForm):
    custom_category = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': input_base_cls,
            'placeholder': 'Enter new category name (e.g. Panjabi, Jacket, Hoodie)',
            'id': 'id_custom_category'
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'code' in self.fields:
            self.fields['code'].required = False

        # Dynamically include any existing custom categories in the choices without duplicates
        existing_cats = list(dict.fromkeys(Product.objects.exclude(category__in=['', None]).values_list('category', flat=True)))
        default_cats = [c[0] for c in Product.CATEGORY_CHOICES]
        all_cats = []
        for c in default_cats:
            if c != 'Other' and (c, c) not in all_cats:
                all_cats.append((c, c))
        for c in existing_cats:
            if c != 'Other' and (c, c) not in all_cats:
                all_cats.append((c, c))

        # Check if incoming request data has a custom category
        if self.data and self.data.get('category') == 'Other':
            incoming_custom = self.data.get('custom_category', '').strip()
            if incoming_custom and incoming_custom not in [c[0] for c in all_cats]:
                all_cats.append((incoming_custom, incoming_custom))

        all_cats.append(('Other', 'Other (Create New Category)'))
        self.fields['category'].choices = all_cats
        self.fields['category'].widget.choices = all_cats

    def clean_category(self):
        category = self.cleaned_data.get('category')
        custom_category = self.data.get('custom_category', '').strip()
        if category == 'Other' and custom_category:
            return custom_category
        return category

    def clean(self):
        cleaned_data = super().clean()
        category = cleaned_data.get('category')
        custom_category = cleaned_data.get('custom_category', '').strip()

        if category == 'Other' and custom_category:
            cleaned_data['category'] = custom_category

        return cleaned_data

    class Meta:
        model = Product
        fields = [
            'code', 'name', 'category', 'colour',
            'fabric_type', 'gsm',
            'unit_cost', 'price', 'photo',
            'size_s', 'size_m', 'size_l', 'size_xl', 'size_xxl',
            's_chest', 's_length', 's_shoulder',
            'm_chest', 'm_length', 'm_shoulder',
            'l_chest', 'l_length', 'l_shoulder',
            'xl_chest', 'xl_length', 'xl_shoulder',
            'xxl_chest', 'xxl_length', 'xxl_shoulder',
        ]
        widgets = {
            'code': forms.TextInput(attrs={
                'class': f"{input_base_cls} font-mono uppercase tracking-wider",
                'placeholder': 'Auto-generated or custom (e.g. MFB-TSH-NVY-001)',
                'id': 'add-product-code'
            }),
            'name': forms.TextInput(attrs={
                'class': input_base_cls,
                'placeholder': 'e.g. Lacoste Polo White',
                'required': True
            }),
            'category': forms.Select(attrs={
                'class': input_base_cls
            }),
            'colour': forms.TextInput(attrs={
                'class': input_base_cls,
                'placeholder': 'e.g. Navy Blue'
            }),
            'fabric_type': forms.TextInput(attrs={
                'class': input_base_cls,
                'placeholder': 'e.g. 100% Cotton, Pique, Fleece'
            }),
            'gsm': forms.TextInput(attrs={
                'class': input_base_cls,
                'placeholder': 'e.g. 180 GSM, 220 GSM'
            }),
            'unit_cost': forms.NumberInput(attrs={
                'class': input_base_cls,
                'step': '0.01',
                'min': '0',
                'placeholder': '0.00'
            }),
            'price': forms.NumberInput(attrs={
                'class': input_base_cls,
                'step': '0.01',
                'min': '0',
                'placeholder': '0.00'
            }),
            'photo': forms.FileInput(attrs={
                'class': 'w-full text-xs text-slate-500 dark:text-slate-400 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-blue-600 file:text-white hover:file:bg-blue-700 cursor-pointer transition',
                'accept': 'image/*'
            }),
            'size_s': forms.NumberInput(attrs={'class': size_input_cls, 'min': '0'}),
            'size_m': forms.NumberInput(attrs={'class': size_input_cls, 'min': '0'}),
            'size_l': forms.NumberInput(attrs={'class': size_input_cls, 'min': '0'}),
            'size_xl': forms.NumberInput(attrs={'class': size_input_cls, 'min': '0'}),
            'size_xxl': forms.NumberInput(attrs={'class': size_input_cls, 'min': '0'}),
            
            # Size Chart widgets (default empty with placeholder '-')
            's_chest': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            's_length': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            's_shoulder': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),

            'm_chest': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'm_length': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'm_shoulder': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),

            'l_chest': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'l_length': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'l_shoulder': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),

            'xl_chest': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'xl_length': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'xl_shoulder': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),

            'xxl_chest': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'xxl_length': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
            'xxl_shoulder': forms.NumberInput(attrs={'class': chart_input_cls, 'step': '0.5', 'placeholder': '-'}),
        }
