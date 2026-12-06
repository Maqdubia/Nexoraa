from django.contrib.auth.models import User
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import (
    UserProfile,
    Education,
    Skill,
    Experience,
    SkillGap,
)



# =========================================
# REGISTER
# =========================================

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=10,
        trim_whitespace=False,
    )

    class Meta:
        model = User
        fields = ["username", "email", "password"]

    def validate_email(self, value):
        value = value.strip().lower()

        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "An account with this email already exists."
            )

        return value

    def validate_username(self, value):
        value = value.strip()

        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(
                "This username is already taken."
            )

        return value

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages)

        return value

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
            is_active=False,
        )



# =========================================
# USER PROFILE
# =========================================

class UserProfileSerializer(serializers.ModelSerializer):

    class Meta:
        model = UserProfile

        fields = [
            "id",
            "full_name",
            "phone",
            "location",
            "date_of_birth",
            "bio",
            "profile_picture",
        ]


# =========================================
# EDUCATION
# =========================================

class EducationSerializer(serializers.ModelSerializer):

    class Meta:
        model = Education

        fields = [
            "id",
            "institution",
            "degree",
            "field_of_study",
            "start_year",
            "end_year",
            "description",
        ]


# =========================================
# SKILL
# =========================================

class SkillSerializer(serializers.ModelSerializer):

    class Meta:
        model = Skill

        fields = [
            "id",
            "name",
            "level",
        ]


# =========================================
# EXPERIENCE
# =========================================

class ExperienceSerializer(serializers.ModelSerializer):

    class Meta:
        model = Experience

        fields = [
            "id",
            "company",
            "job_title",
            "start_date",
            "end_date",
            "currently_working",
            "description",
        ]


# =========================================
# SKILL GAP SERIALIZER
# =========================================

class SkillGapSerializer(serializers.ModelSerializer):

    class Meta:
        model = SkillGap

        fields = [
            "id",
            "user",
            "resume",
            "required_skills",
            "user_skills",
            "missing_skills",
            "match_percentage",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "user",
            "user_skills",
            "missing_skills",
            "match_percentage",
            "created_at",
        ]



   
# =========================================
# EMAIL LOGIN / JWT AUTHENTICATION
# =========================================


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):

    def to_internal_value(self, data):
        data = data.copy()

        identifier = (
            data.get("email")
            or data.get("username")
            or data.get("user")
            or ""
        ).strip()

        data[self.username_field] = identifier

        return super().to_internal_value(data)

    def validate(self, attrs):
        identifier = attrs.get(self.username_field, "").strip()

        user = User.objects.filter(
            email__iexact=identifier
        ).first()

        if not user:
            user = User.objects.filter(
                username__iexact=identifier
            ).first()

        if user:
            attrs[self.username_field] = user.username

        return super().validate(attrs)

        if user:
            attrs[self.username_field] = user.get_username()

        return super().validate(attrs)
