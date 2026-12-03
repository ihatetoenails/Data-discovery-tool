search_questions = [
    "Найди таблицу с клиентами",

    "Найди таблицу с сотрудниками",

    "Найди все таблицы с колонкой Email",

    "Найди таблицу с информацией о заказах",

    "Найди таблицы с информацией о транзакциях"
]


if __name__ == "__main__":

    print("Тестовые вопросы для поисковой системы:\n")

    for number, question in enumerate(search_questions, start=1):
        print(f"{number}. {question}")