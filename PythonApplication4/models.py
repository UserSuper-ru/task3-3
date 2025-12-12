from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from typing import Optional


db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(32), unique=True, index=True, nullable=False)
    email = db.Column(db.String(120), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    is_admin = db.Column(db.Boolean, default=False, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    orders = db.relationship("Order", backref="user", lazy="dynamic", cascade="all, delete-orphan")
    notifications = db.relationship("Notification", backref="user", lazy="dynamic", cascade="all, delete-orphan")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<User {self.username} admin={self.is_admin}>"


class Category(db.Model):
    __tablename__ = "category"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, index=True, nullable=False)

    books = db.relationship("Book", backref="category", lazy="dynamic")

    def __repr__(self) -> str:
        return f"<Category {self.name}>"


class Book(db.Model):
    __tablename__ = "book"

    STATUS_ACTIVE = "active"      # видна и доступна
    STATUS_HIDDEN = "hidden"      # скрыта из каталога
    STATUS_ARCHIVED = "archived"  # не продается/не сдается

    id = db.Column(db.Integer, primary_key=True)

    title = db.Column(db.String(160), nullable=False, index=True)
    author = db.Column(db.String(120), nullable=False, index=True)
    year = db.Column(db.Integer, nullable=False, index=True)

    description = db.Column(db.Text, default="", nullable=False)

    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)

    # Цена покупки и аренды
    price_buy = db.Column(db.Integer, nullable=False, default=0)          # условные рубли
    price_rent_2w = db.Column(db.Integer, nullable=False, default=0)      # 2 недели
    price_rent_1m = db.Column(db.Integer, nullable=False, default=0)      # 1 месяц (30 дней)
    price_rent_3m = db.Column(db.Integer, nullable=False, default=0)      # 3 месяца (90 дней)

    # Доступность (склад)
    stock_buy = db.Column(db.Integer, nullable=False, default=0)          # сколько копий можно купить
    stock_rent = db.Column(db.Integer, nullable=False, default=0)         # сколько копий можно взять в аренду

    status = db.Column(db.String(20), nullable=False, default=STATUS_ACTIVE)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, onupdate=datetime.utcnow)

    orders = db.relationship("Order", backref="book", lazy="dynamic", cascade="all, delete-orphan")

    @property
    def is_visible_in_catalog(self) -> bool:
        return self.status == self.STATUS_ACTIVE

    @property
    def can_buy(self) -> bool:
        return self.status == self.STATUS_ACTIVE and self.stock_buy > 0 and self.price_buy >= 0

    @property
    def can_rent(self) -> bool:
        return self.status == self.STATUS_ACTIVE and self.stock_rent > 0 and (
            self.price_rent_2w >= 0 or self.price_rent_1m >= 0 or self.price_rent_3m >= 0
        )

    def __repr__(self) -> str:
        return f"<Book {self.title!r} by {self.author} ({self.year})>"


class Order(db.Model):
    __tablename__ = "order"

    TYPE_BUY = "buy"
    TYPE_RENT = "rent"

    RENT_2W = "2w"
    RENT_1M = "1m"
    RENT_3M = "3m"

    STATUS_ACTIVE = "active"      # аренда активна или покупка подтверждена
    STATUS_COMPLETED = "completed"  # аренда завершена (возврат) или закрыта
    STATUS_OVERDUE = "overdue"    # аренда просрочена

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey("book.id"), nullable=False)

    order_type = db.Column(db.String(10), nullable=False)  # buy/rent
    price = db.Column(db.Integer, nullable=False, default=0)

    rent_plan = db.Column(db.String(10), nullable=True)    # 2w/1m/3m
    rent_start = db.Column(db.Date, nullable=True)
    rent_due = db.Column(db.Date, nullable=True)

    status = db.Column(db.String(20), nullable=False, default=STATUS_ACTIVE)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    reminder_sent_at = db.Column(db.DateTime, nullable=True)

    def is_rent(self) -> bool:
        return self.order_type == self.TYPE_RENT

    def is_buy(self) -> bool:
        return self.order_type == self.TYPE_BUY

    def days_left(self) -> Optional[int]:
        if not self.is_rent() or not self.rent_due:
            return None
        return (self.rent_due - date.today()).days


    def __repr__(self) -> str:
        return f"<Order {self.id} {self.order_type} user={self.user_id} book={self.book_id} status={self.status}>"


class Notification(db.Model):
    __tablename__ = "notification"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    title = db.Column(db.String(140), nullable=False)
    body = db.Column(db.String(400), nullable=False)

    is_read = db.Column(db.Boolean, default=False, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<Notification {self.id} user={self.user_id} read={self.is_read}>"
