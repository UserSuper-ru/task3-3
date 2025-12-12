from models import db, Category, Book, User


def seed_default_data():
    # Категории
    categories = [
        "Фантастика",
        "Классика",
        "Научпоп",
        "Фэнтези",
        "Детектив",
        "Психология",
    ]

    existing = {c.name for c in Category.query.all()}
    cat_objs = {}
    for name in categories:
        if name not in existing:
            c = Category(name=name)
            db.session.add(c)
            cat_objs[name] = c
        else:
            cat_objs[name] = Category.query.filter_by(name=name).first()

    db.session.commit()

    # Любимые книги (примерная подборка)
    books = [
        {
            "title": "Дюна",
            "author": "Фрэнк Герберт",
            "year": 1965,
            "category": "Фантастика",
            "description": "Эпическая сага о власти, религии и будущем человечества.",
            "price_buy": 790,
            "price_rent_2w": 149,
            "price_rent_1m": 249,
            "price_rent_3m": 449,
            "stock_buy": 7,
            "stock_rent": 5,
        },
        {
            "title": "1984",
            "author": "Джордж Оруэлл",
            "year": 1949,
            "category": "Классика",
            "description": "Антиутопия о тотальном контроле и подавлении личности.",
            "price_buy": 490,
            "price_rent_2w": 99,
            "price_rent_1m": 169,
            "price_rent_3m": 299,
            "stock_buy": 10,
            "stock_rent": 8,
        },
        {
            "title": "Мастер и Маргарита",
            "author": "Михаил Булгаков",
            "year": 1966,
            "category": "Классика",
            "description": "Роман о любви, свободе, выборе и загадочных событиях в Москве.",
            "price_buy": 650,
            "price_rent_2w": 129,
            "price_rent_1m": 219,
            "price_rent_3m": 399,
            "stock_buy": 6,
            "stock_rent": 6,
        },
        {
            "title": "Сапиенс. Краткая история человечества",
            "author": "Юваль Ной Харари",
            "year": 2011,
            "category": "Научпоп",
            "description": "О том, как Homo sapiens стал доминирующим видом.",
            "price_buy": 890,
            "price_rent_2w": 169,
            "price_rent_1m": 279,
            "price_rent_3m": 499,
            "stock_buy": 8,
            "stock_rent": 5,
        },
        {
            "title": "Шерлок Холмс: Собрание рассказов",
            "author": "Артур Конан Дойл",
            "year": 1892,
            "category": "Детектив",
            "description": "Классические расследования легендарного сыщика.",
            "price_buy": 540,
            "price_rent_2w": 109,
            "price_rent_1m": 179,
            "price_rent_3m": 329,
            "stock_buy": 9,
            "stock_rent": 7,
        },
        {
            "title": "Гарри Поттер и философский камень",
            "author": "Дж. К. Роулинг",
            "year": 1997,
            "category": "Фэнтези",
            "description": "Начало истории о школе магии и взрослении героя.",
            "price_buy": 620,
            "price_rent_2w": 119,
            "price_rent_1m": 199,
            "price_rent_3m": 359,
            "stock_buy": 12,
            "stock_rent": 10,
        },
        {
            "title": "Думай медленно… решай быстро",
            "author": "Даниэль Канеман",
            "year": 2011,
            "category": "Психология",
            "description": "О двух системах мышления и когнитивных искажениях.",
            "price_buy": 910,
            "price_rent_2w": 179,
            "price_rent_1m": 299,
            "price_rent_3m": 549,
            "stock_buy": 5,
            "stock_rent": 4,
        },
    ]

    existing_books = {(b.title, b.author) for b in Book.query.all()}
    for b in books:
        key = (b["title"], b["author"])
        if key in existing_books:
            continue
        book = Book(
            title=b["title"],
            author=b["author"],
            year=b["year"],
            category_id=cat_objs[b["category"]].id,
            description=b["description"],
            price_buy=b["price_buy"],
            price_rent_2w=b["price_rent_2w"],
            price_rent_1m=b["price_rent_1m"],
            price_rent_3m=b["price_rent_3m"],
            stock_buy=b["stock_buy"],
            stock_rent=b["stock_rent"],
            status=Book.STATUS_ACTIVE,
        )
        db.session.add(book)

    # Админ по умолчанию (для удобства проверки)
    # Логин: admin, пароль: admin123
    if not User.query.filter_by(username="admin").first():
        admin = User(username="admin", email="admin@example.com", is_admin=True)
        admin.set_password("admin123")
        db.session.add(admin)

    db.session.commit()
