"""
Identity — User, StaffProfile, Partner, PartnerUser, EmailOTP.

The User model uses email as the sole identity. There is no separate
"customer" and "partner" user — a user becomes a partner by acquiring
a PartnerUser row.
"""

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from core.models.base import (
    AuditModel,
    SoftDeleteModel,
    TimeStampedModel,
    UUIDModel,
)
from core.models.managers import SoftDeleteManager
from django.contrib.auth.models import BaseUserManager
from core.models.managers import SoftDeleteQuerySet


class UserManager(BaseUserManager.from_queryset(SoftDeleteQuerySet)):
    """Email as USERNAME_FIELD. Inherits SoftDeleteQuerySet so .alive() works."""

    use_in_migrations = True

    def create_user(self, email: str, password: str | None = None, **extra):
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra)


class User(
    AbstractBaseUser,
    PermissionsMixin,
    UUIDModel,
    TimeStampedModel,
    SoftDeleteModel,
):
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=32, blank=True, default="")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    is_customer = models.BooleanField(default=True)
    is_partner_owner = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    locale = models.CharField(max_length=8, default="en")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        db_table = "accounts_user"
        indexes = [
            models.Index(fields=["email"], name="user_email_idx"),
        ]

    def __str__(self) -> str:
        return self.email

    @property
    def full_name(self) -> str:
        return self.email.split("@")[0]


class StaffProfile(UUIDModel, TimeStampedModel):
    ROLE_CHOICES = [
        ("SA", "Super Administrator"),
        ("EA", "Executive Administrator"),
        ("OM", "Operations Manager"),
        ("BM", "Booking Manager"),
        ("TC", "Travel Consultant"),
        ("FM", "Finance Manager"),
        ("CM", "Content Manager"),
        ("TO", "Tour Coordinator"),
        ("AU", "Read-Only Auditor"),
        ("PSM", "Partner Success Manager"),
        ("CO", "Compliance Officer"),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name="staff_profile",
    )
    role = models.CharField(max_length=8, choices=ROLE_CHOICES)
    country_scope = models.JSONField(default=list)  # [] = all
    mfa_enforced = models.BooleanField(default=False)

    class Meta:
        db_table = "accounts_staff_profile"


class Partner(UUIDModel, TimeStampedModel, SoftDeleteModel, AuditModel):
    KIND_CHOICES = [("business", "Business"), ("individual", "Individual")]
    STATUS_CHOICES = [
        ("applicant", "Applicant"),
        ("active", "Active"),
        ("suspended", "Suspended"),
        ("terminated", "Terminated"),
    ]

    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    legal_name = models.CharField(max_length=200)
    trading_name = models.CharField(max_length=200, blank=True, default="")
    country = models.CharField(max_length=2)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default="applicant",
        db_index=True,
    )
    risk_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    account_manager = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    metadata = models.JSONField(default=dict)

    class Meta:
        db_table = "accounts_partner"


class PartnerUser(UUIDModel, TimeStampedModel):
    ROLE_CHOICES = [
        ("owner", "Owner"),
        ("manager", "Manager"),
        ("revenue", "Revenue"),
        ("front_desk", "Front desk"),
        ("finance", "Finance"),
    ]

    partner = models.ForeignKey(
        Partner,
        on_delete=models.CASCADE,
        related_name="team",
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="partner_memberships",
    )
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_partner_user"
        unique_together = [("partner", "user", "role")]


class EmailOTP(UUIDModel, TimeStampedModel):
    PURPOSE_CHOICES = [
        ("signup_verify", "Signup verify"),
        ("password_reset", "Password reset"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="otps",
    )
    purpose = models.CharField(max_length=32, choices=PURPOSE_CHOICES)
    code_hash = models.CharField(max_length=255)
    expires_at = models.DateTimeField(db_index=True)
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "accounts_email_otp"
