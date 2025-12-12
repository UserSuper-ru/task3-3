from datetime import datetime, date, timedelta

from flask import Flask, render_template, redirect, url_for, flash, request, abort
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from sqlalchemy import or_

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import Config
from models import db, User, Category, Book, Order, Notification
from forms import RegisterForm, LoginForm, CatalogFilterForm, BookForm, SimpleActionForm
from seed import seed_default_data

from flask_wtf.csrf import CSRFProtect


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    CSRFProtect(app)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = "login"
    login_manager.login_message_category = "warning"
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        return User.query.get(int(user_id))

    def admin_required():
        if not current_user.is_authenticated:
            abort(403)
        if not current_user.is_admin:
            abort(403)

    def add_notification(user_id: int, title: str, body: str) -> None:
        n = Notification(user_id=user_id, title=title.strip()[:140], body=body.strip()[:400], is_read=False)
        db.session.add(n)
        db.session.commit()

    def unread_notifications_count(user: User) -> int:
        return user.notifications.filter_by(is_read=False).count()

    @app.context_processor
    def inject_globals():
        unread = 0
        if current_user.is_authenticated:
            unread = unread_notifications_count(current_user)
        return {"unread_notifications_count": unread}

    def update_overdue_orders() -> int:
        # Перевод аренды в overdue, если срок прошел и аренда еще активна
        today = date.today()
        q = Order.query.filter(
            Order.order_type == Order.TYPE_RENT,
            Order.status == Order.STATUS_ACTIVE,
            Order.rent_due.isnot(None),
            Order.rent_due < today,
        )
        count = 0
        for o in q.all():
            o.status = Order.STATUS_OVERDUE
            count += 1
        if count:
            db.session.commit()
        return count

    def send_rent_expiry_reminders(days_before: int = 2) -> int:
        # Создает уведомления пользователям за N дней до окончания аренды
        today = date.today()
        target = today + timedelta(days=days_before)

        q = Order.query.filter(
            Order.order_type == Order.TYPE_RENT,
            Order.status.in_([Order.STATUS_ACTIVE, Order.STATUS_OVERDUE]),
            Order.rent_due.isnot(None),
            Order.rent_due <= target,
            Order.rent_due >= today,  # только будущие окончания
            Order.reminder_sent_at.is_(None),
        )

        sent = 0
        for o in q.all():
            days_left = (o.rent_due - today).days
            title = "Напоминание об окончании аренды"
            body = (
                f"Срок аренды книги «{o.book.title}» (автор: {o.book.author}) заканчивается "
                f"{o.rent_due.strftime('%d.%m.%Y')} (осталось дней: {days_left})."
            )
            add_notification(o.user_id, title, body)
            o.reminder_sent_at = datetime.utcnow()
            sent += 1

        if sent:
            db.session.commit()
        return sent

    def scheduler_job():
        with app.app_context():
            update_overdue_orders()
            send_rent_expiry_reminders(days_before=2)

    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(
        func=scheduler_job,
        trigger=IntervalTrigger(hours=1),
        id="rent_reminders",
        replace_existing=True,
    )

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("catalog"))
        form = RegisterForm()
        if form.validate_on_submit():
            user = User(
                username=form.username.data.strip(),
                email=form.email.data.strip().lower(),
                is_admin=False,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            flash("Аккаунт создан. Теперь можно войти.", "success")
            return redirect(url_for("login"))
        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("catalog"))
        form = LoginForm()
        if form.validate_on_submit():
            login_value = form.login.data.strip()
            user = User.query.filter(
                or_(User.username == login_value, User.email == login_value.lower())
            ).first()
            if user and user.check_password(form.password.data):
                login_user(user, remember=True)
                flash("Вход выполнен.", "success")
                next_url = request.args.get("next")
                return redirect(next_url or url_for("catalog"))
            flash("Неверный логин/email или пароль.", "danger")
        return render_template("login.html", form=form)

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        flash("Вы вышли из аккаунта.", "info")
        return redirect(url_for("index"))

    @app.route("/catalog", methods=["GET", "POST"])
    def catalog():
        form = CatalogFilterForm()
        form.set_choices()

        # Забираем параметры фильтра из query string, чтобы работало без POST
        q = request.args.get("q", "").strip()
        category_id = int(request.args.get("category_id", "0") or 0)
        author = request.args.get("author", "").strip()
        year = request.args.get("year", "").strip()
        sort = request.args.get("sort", "new")
        only_available = request.args.get("only_available", "0") == "1"

        # Подготовим значения формы (для сохранения выбранных)
        if request.method == "GET":
            form.q.data = q
            form.category_id.data = category_id
            form.author.data = author
            form.year.data = int(year) if year.isdigit() else None
            form.sort.data = sort
            form.only_available.data = only_available

        query = Book.query.filter(Book.status != Book.STATUS_ARCHIVED)

        # Публичность каталога: показываем active и hidden только админу
        if not (current_user.is_authenticated and current_user.is_admin):
            query = query.filter(Book.status == Book.STATUS_ACTIVE)

        if q:
            query = query.filter(or_(Book.title.ilike(f"%{q}%"), Book.author.ilike(f"%{q}%")))
        if category_id and category_id != 0:
            query = query.filter(Book.category_id == category_id)
        if author:
            query = query.filter(Book.author.ilike(f"%{author}%"))
        if year.isdigit():
            query = query.filter(Book.year == int(year))
        if only_available:
            query = query.filter(or_(Book.stock_buy > 0, Book.stock_rent > 0))

        if sort == "year_asc":
            query = query.order_by(Book.year.asc(), Book.title.asc())
        elif sort == "year_desc":
            query = query.order_by(Book.year.desc(), Book.title.asc())
        elif sort == "title_asc":
            query = query.order_by(Book.title.asc())
        elif sort == "author_asc":
            query = query.order_by(Book.author.asc(), Book.title.asc())
        else:
            query = query.order_by(Book.created_at.desc())

        books = query.limit(200).all()

        # Для удобного фильтра по авторам в UI
        authors = [a[0] for a in db.session.query(Book.author).distinct().order_by(Book.author.asc()).all()]

        return render_template("book_list.html", form=form, books=books, authors=authors)

    @app.get("/book/<int:book_id>")
    def book_detail(book_id: int):
        book = Book.query.get_or_404(book_id)

        if book.status == Book.STATUS_ARCHIVED:
            abort(404)

        if book.status != Book.STATUS_ACTIVE and not (current_user.is_authenticated and current_user.is_admin):
            abort(404)

        buy_form = SimpleActionForm()
        rent_form = SimpleActionForm()

        return render_template("book_detail.html", book=book, buy_form=buy_form, rent_form=rent_form)

    def rent_plan_to_days(plan: str) -> int:
        if plan == Order.RENT_2W:
            return 14
        if plan == Order.RENT_1M:
            return 30
        if plan == Order.RENT_3M:
            return 90
        raise ValueError("Unknown rent plan")

    def rent_plan_label(plan: str) -> str:
        if plan == Order.RENT_2W:
            return "2 недели"
        if plan == Order.RENT_1M:
            return "1 месяц"
        if plan == Order.RENT_3M:
            return "3 месяца"
        return plan

    @app.post("/book/<int:book_id>/buy")
    @login_required
    def buy_book(book_id: int):
        book = Book.query.get_or_404(book_id)
        if book.status != Book.STATUS_ACTIVE:
            flash("Книга сейчас недоступна для покупки.", "warning")
            return redirect(url_for("book_detail", book_id=book.id))
        if book.stock_buy <= 0:
            flash("Нет доступных копий для покупки.", "warning")
            return redirect(url_for("book_detail", book_id=book.id))

        # списание со склада
        book.stock_buy -= 1

        order = Order(
            user_id=current_user.id,
            book_id=book.id,
            order_type=Order.TYPE_BUY,
            price=book.price_buy,
            status=Order.STATUS_ACTIVE,
        )
        db.session.add(order)
        db.session.commit()

        flash("Покупка оформлена. Книга добавлена в вашу библиотеку.", "success")
        return redirect(url_for("my_library"))

    @app.route("/book/<int:book_id>/rent", methods=["GET", "POST"])
    @login_required
    def rent_book(book_id: int):
        book = Book.query.get_or_404(book_id)
        if book.status != Book.STATUS_ACTIVE:
            flash("Книга сейчас недоступна для аренды.", "warning")
            return redirect(url_for("book_detail", book_id=book.id))
        if book.stock_rent <= 0:
            flash("Нет доступных копий для аренды.", "warning")
            return redirect(url_for("book_detail", book_id=book.id))

        # простой выбор тарифа через query string или POST
        plan = request.form.get("plan") or request.args.get("plan") or ""
        plan = plan.strip()

        # GET – страница выбора тарифа
        if request.method == "GET":
            return render_template("book_detail.html", book=book, buy_form=SimpleActionForm(), rent_form=SimpleActionForm(), show_rent_plans=True)

        # POST – оформление аренды
        if plan not in (Order.RENT_2W, Order.RENT_1M, Order.RENT_3M):
            flash("Выберите срок аренды.", "warning")
            return redirect(url_for("book_detail", book_id=book.id))

        price = {
            Order.RENT_2W: book.price_rent_2w,
            Order.RENT_1M: book.price_rent_1m,
            Order.RENT_3M: book.price_rent_3m,
        }[plan]

        start = date.today()
        due = start + timedelta(days=rent_plan_to_days(plan))

        # списание со склада аренды
        book.stock_rent -= 1

        order = Order(
            user_id=current_user.id,
            book_id=book.id,
            order_type=Order.TYPE_RENT,
            price=price,
            rent_plan=plan,
            rent_start=start,
            rent_due=due,
            status=Order.STATUS_ACTIVE,
        )
        db.session.add(order)
        db.session.commit()

        flash(f"Аренда оформлена на срок: {rent_plan_label(plan)}. Дата окончания: {due.strftime('%d.%m.%Y')}.", "success")
        return redirect(url_for("my_library"))

    @app.get("/my")
    @login_required
    def my_library():
        # обновим просрочку при заходе
        update_overdue_orders()

        orders = current_user.orders.order_by(Order.created_at.desc()).limit(200).all()
        return render_template("my_library.html", orders=orders)

    @app.get("/notifications")
    @login_required
    def notifications():
        items = current_user.notifications.order_by(Notification.created_at.desc()).limit(200).all()
        return render_template("notifications.html", items=items)

    @app.post("/notifications/<int:n_id>/read")
    @login_required
    def mark_notification_read(n_id: int):
        n = Notification.query.get_or_404(n_id)
        if n.user_id != current_user.id and not current_user.is_admin:
            abort(403)
        n.is_read = True
        db.session.commit()
        return redirect(url_for("notifications"))

    # ------------------------
    # Админка
    # ------------------------

    @app.get("/admin")
    @login_required
    def admin_dashboard():
        admin_required()
        total_books = Book.query.count()
        total_users = User.query.count()
        total_orders = Order.query.count()

        active_rents = Order.query.filter(Order.order_type == Order.TYPE_RENT, Order.status == Order.STATUS_ACTIVE).count()
        overdue_rents = Order.query.filter(Order.order_type == Order.TYPE_RENT, Order.status == Order.STATUS_OVERDUE).count()

        return render_template(
            "admin/dashboard.html",
            total_books=total_books,
            total_users=total_users,
            total_orders=total_orders,
            active_rents=active_rents,
            overdue_rents=overdue_rents,
        )

    @app.get("/admin/books")
    @login_required
    def admin_books():
        admin_required()
        books = Book.query.order_by(Book.updated_at.desc()).limit(500).all()
        return render_template("admin/books.html", books=books)

    @app.route("/admin/books/new", methods=["GET", "POST"])
    @login_required
    def admin_book_new():
        admin_required()
        form = BookForm()
        form.set_category_choices()

        if form.validate_on_submit():
            book = Book(
                title=form.title.data.strip(),
                author=form.author.data.strip(),
                year=form.year.data,
                description=(form.description.data or "").strip(),
                category_id=form.category_id.data,
                price_buy=form.price_buy.data,
                price_rent_2w=form.price_rent_2w.data,
                price_rent_1m=form.price_rent_1m.data,
                price_rent_3m=form.price_rent_3m.data,
                stock_buy=form.stock_buy.data,
                stock_rent=form.stock_rent.data,
                status=form.status.data,
            )
            db.session.add(book)
            db.session.commit()
            flash("Книга добавлена.", "success")
            return redirect(url_for("admin_books"))

        return render_template("admin/book_form.html", form=form, mode="new")

    @app.route("/admin/books/<int:book_id>/edit", methods=["GET", "POST"])
    @login_required
    def admin_book_edit(book_id: int):
        admin_required()
        book = Book.query.get_or_404(book_id)

        form = BookForm()
        form.set_category_choices()

        if request.method == "GET":
            form.title.data = book.title
            form.author.data = book.author
            form.year.data = book.year
            form.description.data = book.description
            form.category_id.data = book.category_id
            form.price_buy.data = book.price_buy
            form.price_rent_2w.data = book.price_rent_2w
            form.price_rent_1m.data = book.price_rent_1m
            form.price_rent_3m.data = book.price_rent_3m
            form.stock_buy.data = book.stock_buy
            form.stock_rent.data = book.stock_rent
            form.status.data = book.status

        if form.validate_on_submit():
            book.title = form.title.data.strip()
            book.author = form.author.data.strip()
            book.year = form.year.data
            book.description = (form.description.data or "").strip()
            book.category_id = form.category_id.data
            book.price_buy = form.price_buy.data
            book.price_rent_2w = form.price_rent_2w.data
            book.price_rent_1m = form.price_rent_1m.data
            book.price_rent_3m = form.price_rent_3m.data
            book.stock_buy = form.stock_buy.data
            book.stock_rent = form.stock_rent.data
            book.status = form.status.data
            db.session.commit()
            flash("Книга обновлена.", "success")
            return redirect(url_for("admin_books"))

        return render_template("admin/book_form.html", form=form, mode="edit", book=book)

    @app.post("/admin/books/<int:book_id>/delete")
    @login_required
    def admin_book_delete(book_id: int):
        admin_required()
        book = Book.query.get_or_404(book_id)
        db.session.delete(book)
        db.session.commit()
        flash("Книга удалена.", "info")
        return redirect(url_for("admin_books"))

    @app.get("/admin/orders")
    @login_required
    def admin_orders():
        admin_required()
        update_overdue_orders()

        kind = request.args.get("kind", "all")
        q = Order.query

        if kind == "rent":
            q = q.filter(Order.order_type == Order.TYPE_RENT)
        elif kind == "buy":
            q = q.filter(Order.order_type == Order.TYPE_BUY)

        orders = q.order_by(Order.created_at.desc()).limit(500).all()
        return render_template("admin/orders.html", orders=orders, kind=kind)

    @app.post("/admin/run-reminders")
    @login_required
    def admin_run_reminders():
        admin_required()
        update_overdue_orders()
        sent = send_rent_expiry_reminders(days_before=2)
        flash(f"Запущено напоминание. Отправлено уведомлений: {sent}.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.get("/admin/users")
    @login_required
    def admin_users():
        admin_required()
        users = User.query.order_by(User.created_at.desc()).limit(500).all()
        return render_template("admin/users.html", users=users)

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("base.html", content_title="Доступ запрещен", simple_message="У вас нет прав для просмотра этой страницы."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("base.html", content_title="Не найдено", simple_message="Страница не найдена."), 404

    with app.app_context():
        db.create_all()
        seed_default_data()
        if not scheduler.running:
            scheduler.start()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
