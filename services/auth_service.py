"""Сервис авторизации, регистрации и строгой проверки безопасности паролей (bcrypt + PostgreSQL)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

import bcrypt
from sqlalchemy import func, select

from db.database import get_session
from db.models import User

SPECIAL_CHARS_PATTERN = re.compile(r"[!@#$%^&*()_+\-=\[\]{};:'\",.<>/?\\|`~№]")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ROLE_LABELS: dict[str, str] = {
    "user": "Покупатель",
    "moderator": "Модератор",
    "admin": "Администратор",
}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "user": frozenset(),
    "moderator": frozenset({"admin.access", "catalog.write", "prices.sync"}),
    "admin": frozenset(
        {
            "admin.access",
            "catalog.write",
            "prices.sync",
            "analytics.view",
            "users.manage",
            "db.manage",
        }
    ),
}

VALID_ROLES: tuple[str, ...] = ("user", "moderator", "admin")


@dataclass
class PasswordCheckResult:
    has_min_length: bool
    has_upper: bool
    has_lower: bool
    has_digit: bool
    has_special: bool

    @property
    def is_valid(self) -> bool:
        return (
            self.has_min_length
            and self.has_upper
            and self.has_lower
            and self.has_digit
            and self.has_special
        )

    @property
    def passed_count(self) -> int:
        return sum(
            [
                self.has_min_length,
                self.has_upper,
                self.has_lower,
                self.has_digit,
                self.has_special,
            ]
        )

    @property
    def strength_percent(self) -> int:
        return int((self.passed_count / 5) * 100)

    @property
    def strength_label(self) -> str:
        c = self.passed_count
        if c == 0:
            return "Введите пароль"
        if c <= 2:
            return "Слабый"
        if c == 3:
            return "Средний"
        if c == 4:
            return "Почти надёжный"
        return "Надёжный пароль"

    def first_error(self) -> str:
        if not self.has_min_length:
            return "Пароль должен содержать минимум 8 символов."
        if not self.has_upper:
            return "Добавьте хотя бы одну заглавную букву (A–Z или А–Я)."
        if not self.has_lower:
            return "Добавьте хотя бы одну строчную букву (a–z или а–я)."
        if not self.has_digit:
            return "Добавьте хотя бы одну цифру (0–9)."
        if not self.has_special:
            return "Добавьте хотя бы один специальный символ (!@#$%^&* и др.)."
        return ""


def check_password_security(password: str) -> PasswordCheckResult:
    """Проверяет пароль по стандартам безопасности."""
    return PasswordCheckResult(
        has_min_length=len(password) >= 8,
        has_upper=any(ch.isupper() for ch in password),
        has_lower=any(ch.islower() for ch in password),
        has_digit=any(ch.isdigit() for ch in password),
        has_special=bool(SPECIAL_CHARS_PATTERN.search(password)),
    )


@dataclass
class UserDTO:
    id: int
    name: str
    email: str
    role: str
    created_at: datetime

    @property
    def role_label(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def can_access_admin(self) -> bool:
        return self.has_permission("admin.access")

    def has_permission(self, permission: str) -> bool:
        return permission in ROLE_PERMISSIONS.get(self.role, frozenset())


class AuthService:
    @staticmethod
    def _to_dto(user: User) -> UserDTO:
        return UserDTO(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
            created_at=user.created_at,
        )

    @classmethod
    def register(cls, name: str, email: str, password: str) -> tuple[UserDTO | None, str]:
        name_clean = name.strip()
        email_clean = email.strip().lower()
        if not name_clean or not email_clean or not password:
            return None, "Заполните все обязательные поля."
        if len(name_clean) < 2:
            return None, "Имя должно содержать минимум 2 символа."
        if not EMAIL_PATTERN.match(email_clean):
            return None, "Введите корректный адрес электронной почты."

        pw_check = check_password_security(password)
        if not pw_check.is_valid:
            return None, pw_check.first_error()

        with get_session() as session:
            existing = session.scalar(select(User).where(User.email == email_clean))
            if existing:
                return None, "Пользователь с таким email уже зарегистрирован."

            pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            user = User(name=name_clean, email=email_clean, password_hash=pw_hash, role="user")
            session.add(user)
            session.flush()
            return cls._to_dto(user), f"Аккаунт успешно создан! Добро пожаловать, {user.name}!"

    @classmethod
    def login(cls, email: str, password: str) -> tuple[UserDTO | None, str]:
        email_clean = email.strip().lower()
        if not email_clean or not password:
            return None, "Введите email и пароль."

        with get_session() as session:
            user = session.scalar(select(User).where(User.email == email_clean))
            if not user:
                return None, "Пользователь с таким email не найден."
            if not bcrypt.checkpw(password.encode("utf-8"), user.password_hash.encode("utf-8")):
                return None, "Неверный пароль."
            return cls._to_dto(user), f"Добро пожаловать, {user.name}!"

    @classmethod
    def get_demo_user(cls) -> UserDTO | None:
        with get_session() as session:
            user = session.scalar(select(User).where(User.email == "demo@smartprice.kz"))
            return cls._to_dto(user) if user else None

    @classmethod
    def get_admin_user(cls) -> UserDTO | None:
        with get_session() as session:
            user = session.scalar(select(User).where(User.email == "admin@smartprice.kz"))
            return cls._to_dto(user) if user else None

    @staticmethod
    def require_permission(actor: UserDTO | None, permission: str) -> tuple[bool, str]:
        """Проверяет наличие права RBAC у текущего пользователя."""
        if actor is None:
            return False, "Доступ запрещён: выполните вход с правами администратора."
        if not actor.has_permission(permission):
            return False, f"Доступ запрещён: роль «{actor.role_label}» не имеет прав на это действие."
        return True, ""

    @classmethod
    def get_all_users(cls, actor: UserDTO | None) -> tuple[list[UserDTO], str]:
        ok, err = cls.require_permission(actor, "users.manage")
        if not ok:
            return [], err
        with get_session() as session:
            rows = session.scalars(select(User).order_by(User.id.asc())).all()
            return [cls._to_dto(u) for u in rows], ""

    @classmethod
    def update_user_role(
        cls,
        actor: UserDTO | None,
        target_user_id: int,
        new_role: str,
    ) -> tuple[bool, str]:
        ok, err = cls.require_permission(actor, "users.manage")
        if not ok:
            return False, err
        assert actor is not None

        if new_role not in VALID_ROLES:
            return False, f"Недопустимая роль: {new_role}."
        if actor.id == target_user_id:
            return False, "Нельзя изменить собственную роль."

        with get_session() as session:
            target = session.get(User, target_user_id)
            if not target:
                return False, "Пользователь не найден."
            if target.role == new_role:
                return True, f"У пользователя «{target.name}» уже установлена роль «{ROLE_LABELS[new_role]}»."

            if target.role == "admin" and new_role != "admin":
                admins_count = session.scalar(select(func.count(User.id)).where(User.role == "admin")) or 0
                if admins_count <= 1:
                    return False, "Нельзя снять права с последнего администратора в системе."

            target.role = new_role
            return True, f"Роль пользователя «{target.name}» изменена на «{ROLE_LABELS[new_role]}»."
