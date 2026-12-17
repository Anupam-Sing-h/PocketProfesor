def isolation(client, lesson, a, b, sql):
    import subprocess
    def count():
        return int(subprocess.check_output([*sql, f"select count(*) from chat_history where content_id='{lesson}'"]))
    before = count()
    assert before > 0
    path = f"/contents/{lesson}"
    assert client.get(path, headers=a).status_code == 200
    anonymous = client.get(path).status_code
    other = client.get(path, headers=b).status_code
    history = f"/chat/history/{lesson}"
    read = client.get(history, headers=b)
    delete = client.delete(history, headers=b)
    after = count()
    own = len(client.get(history, headers=a).json()["messages"])
    print(f"anonymous GET={anonymous}, B GET A={other}, B history={read.status_code}, B delete={delete.status_code}")
    print(f"SQL history before={before}, after={after}, A reload={own}")
    return anonymous == 401 and other == 404 and read.status_code in (200,404) and not read.json().get("messages") and delete.status_code in (200,404) and before == after == own
