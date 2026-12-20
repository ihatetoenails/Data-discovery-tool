# Ожидаемые объекты записаны заранее, до запуска поиска.
# Формат: source.table

EVAL_QUERIES = [
    {
        "query": "Где хранятся данные о клиентах?",
        "relevant": ["chinook_db.Customer"]
    },
    {
        "query": "Найди информацию о платежах и транзакциях",
        "relevant": ["chinook_db.Invoice", "chinook_db.InvoiceLine", "files.Invoice.csv", "files.InvoiceLine.csv"]
    },
    {
        "query": "В каких таблицах есть электронная почта?",
        "relevant": ["chinook_db.Customer", "chinook_db.Employee"]
    },
    {
        "query": "Где можно посмотреть информацию о сотрудниках?",
        "relevant": ["chinook_db.Employee"]
    },
    {
        "query": "Найди таблицу с клиентами",
        "relevant": ["chinook_db.Customer"]
    },
    {
        "query": "Найди таблицу с сотрудниками",
        "relevant": ["chinook_db.Employee"]
    },
    {
        "query": "Найди все таблицы с колонкой Email",
        "relevant": ["chinook_db.Customer", "chinook_db.Employee"]
    },
    {
        "query": "Найди таблицу с информацией о заказах",
        "relevant": ["chinook_db.Invoice", "files.Invoice.csv"]
    },
    {
        "query": "Найди таблицы с информацией о транзакциях",
        "relevant": ["chinook_db.InvoiceLine", "files.InvoiceLine.csv"]
    },
    {
        "query": "Где лежат музыкальные треки?",
        "relevant": ["chinook_db.Track", "files.Track.parquet"]
    },
    {
        "query": "Покажи таблицы с альбомами",
        "relevant": ["chinook_db.Album"]
    },
    {
        "query": "Найди данные об исполнителях",
        "relevant": ["chinook_db.Artist"]
    },
    {
        "query": "В какой таблице есть телефон клиента?",
        "relevant": ["chinook_db.Customer"]
    },
    {
        "query": "Где хранятся плейлисты?",
        "relevant": ["chinook_db.Playlist", "chinook_db.PlaylistTrack"]
    },
    {
        "query": "Найди жанры музыки",
        "relevant": ["chinook_db.Genre"]
    },
    {
        "query": "Какие таблицы содержат адрес?",
        "relevant": ["chinook_db.Customer", "chinook_db.Employee", "chinook_db.Invoice", "files.Invoice.csv"]
    }
]
