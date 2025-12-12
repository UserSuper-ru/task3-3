from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, TextAreaField, SubmitField, IntegerField, SelectField, BooleanField
from wtforms.validators import DataRequired, Email, Length, EqualTo, ValidationError, Regexp, NumberRange, Optional

from models import User, Book, Category


class RegisterForm(FlaskForm):
    username = StringField(
        "Имя пользователя",
        validators=[
            DataRequired(),
            Length(min=3, max=32),
            Regexp(r"^[A-Za-z0-9_]+$", message="Разрешены только латиница, цифры и _."),
        ],
    )
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Пароль", validators=[DataRequired(), Length(min=6, max=64)])
    password2 = PasswordField("Повтор пароля", validators=[DataRequired(), EqualTo("password")])
    submit = SubmitField("Создать аккаунт")

    def validate_username(self, field):
        if User.query.filter_by(username=field.data.strip()).first():
            raise ValidationError("Такое имя пользователя уже занято.")

    def validate_email(self, field):
        if User.query.filter_by(email=field.data.strip().lower()).first():
            raise ValidationError("Такой email уже зарегистрирован.")


class LoginForm(FlaskForm):
    login = StringField("Логин или Email", validators=[DataRequired(), Length(min=3, max=120)])
    password = PasswordField("Пароль", validators=[DataRequired(), Length(min=6, max=64)])
    submit = SubmitField("Войти")


class CatalogFilterForm(FlaskForm):
    q = StringField("Поиск", validators=[Optional(), Length(max=80)])
    category_id = SelectField("Категория", coerce=int, validators=[Optional()])
    author = StringField("Автор", validators=[Optional(), Length(max=120)])
    year = IntegerField("Год", validators=[Optional(), NumberRange(min=0, max=3000)])

    sort = SelectField(
        "Сортировка",
        choices=[
            ("new", "Сначала новые"),
            ("year_asc", "Год – по возрастанию"),
            ("year_desc", "Год – по убыванию"),
            ("title_asc", "Название – А..Я"),
            ("author_asc", "Автор – А..Я"),
        ],
        default="new",
        validators=[DataRequired()],
    )

    only_available = BooleanField("Только доступные", default=False)

    submit = SubmitField("Применить")

    def set_choices(self):
        cats = Category.query.order_by(Category.name.asc()).all()
        self.category_id.choices = [(0, "Все")] + [(c.id, c.name) for c in cats]


class RentForm(FlaskForm):
    plan = SelectField(
        "Срок аренды",
        choices=[
            (Book.__name__, "ignore"),  # заглушка, перепишем в app.py
        ],
        validators=[DataRequired()],
    )
    submit = SubmitField("Арендовать")


class SimpleActionForm(FlaskForm):
    submit = SubmitField("Подтвердить")


class BookForm(FlaskForm):
    title = StringField("Название", validators=[DataRequired(), Length(min=2, max=160)])
    author = StringField("Автор", validators=[DataRequired(), Length(min=2, max=120)])
    year = IntegerField("Год написания", validators=[DataRequired(), NumberRange(min=0, max=3000)])
    description = TextAreaField("Описание", validators=[Optional(), Length(max=4000)])

    category_id = SelectField("Категория", coerce=int, validators=[DataRequired()])

    price_buy = IntegerField("Цена покупки", validators=[DataRequired(), NumberRange(min=0, max=10_000_000)])
    price_rent_2w = IntegerField("Аренда 2 недели", validators=[DataRequired(), NumberRange(min=0, max=10_000_000)])
    price_rent_1m = IntegerField("Аренда 1 месяц", validators=[DataRequired(), NumberRange(min=0, max=10_000_000)])
    price_rent_3m = IntegerField("Аренда 3 месяца", validators=[DataRequired(), NumberRange(min=0, max=10_000_000)])

    stock_buy = IntegerField("Остаток для покупки", validators=[DataRequired(), NumberRange(min=0, max=1_000_000)])
    stock_rent = IntegerField("Остаток для аренды", validators=[DataRequired(), NumberRange(min=0, max=1_000_000)])

    status = SelectField(
        "Статус",
        choices=[
            ("active", "Активна"),
            ("hidden", "Скрыта"),
            ("archived", "Архив"),
        ],
        validators=[DataRequired()],
    )

    submit = SubmitField("Сохранить")

    def set_category_choices(self):
        cats = Category.query.order_by(Category.name.asc()).all()
        self.category_id.choices = [(c.id, c.name) for c in cats]
