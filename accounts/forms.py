from django import forms
from .models import User,UserProfile
from .validators import allow_only_images_validator
class UserForm(forms.ModelForm):

    password = forms.CharField(widget=forms.PasswordInput())
    confirm_password = forms.CharField(widget=forms.PasswordInput())

    class Meta:
        model = User
        fields = ['first_name','last_name','username','email','password']

    def clean(self):
        cleaned_data = super(UserForm,self).clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')
        
        if password != confirm_password:
            raise forms.ValidationError(
                "Password does not match"
            )
            
class UserProfileForm(forms.ModelForm):
    # address = forms.CharField(widget=forms.TextInput(attrs={'placeholder':'Start Typing... ','required':'required'}))
    address = forms.CharField(
        widget=forms.HiddenInput()  # We render this manually in the template
    )
    profile_picture = forms.FileField(widget=forms.FileInput(attrs={'class':'btn btn-info'}),validators=[allow_only_images_validator])
    cover_photo = forms.FileField(widget=forms.FileInput(attrs={'class':'btn btn-info'}),validators=[allow_only_images_validator])
    
    
    class Meta:
        model = UserProfile
        fields = ['profile_picture','cover_photo','address','country','state','city','pincode','latitude','longitude']   
        
    def __init__(self,*args,**kwargs):
        super(UserProfileForm,self).__init__(*args,**kwargs)
        for field in self.fields:
            if field == 'latitude' or field == 'longitude':
                self.fields[field].widget.attrs['readonly'] = 'readonly'

    def clean(self):
        cleaned = super().clean()
        lat, lng = cleaned.get('latitude'), cleaned.get('longitude')
        if lat or lng:
            from vendor.geo import parse_point
            point = parse_point(lat, lng)
            if not point:
                raise forms.ValidationError(
                    'Please pick your location on the map or from the address suggestions '
                    '(latitude/longitude look invalid).')
            cleaned['latitude'] = '%.6f' % point[0]
            cleaned['longitude'] = '%.6f' % point[1]
        return cleaned
                
class UserInfoForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name','last_name','phone_number']
        
        