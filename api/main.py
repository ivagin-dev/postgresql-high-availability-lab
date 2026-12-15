from typing import Literal
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI()


class Ticket(BaseModel):
    title: str = Field(min_length=1, max_length=160, pattern=r'\S')
    status: Literal['Новая', 'В работе', 'Готово'] = 'Новая'


@app.exception_handler(psycopg.Error)
async def unavailable(request: Request, exc):
    return JSONResponse({'detail': 'База недоступна. Обновите список.'}, status_code=503)


def connect():
    db = psycopg.connect('postgresql://tickets:local-app@proxy/tickets',
                         connect_timeout=3, row_factory=dict_row,
                         options='-c statement_timeout=5000')
    db.execute("""CREATE TABLE IF NOT EXISTS ticket (
        id serial PRIMARY KEY, title text NOT NULL, status text NOT NULL)""")
    return db


@app.get('/api/tickets')
def listing(q: str = ''):
    with connect() as db:
        return db.execute('SELECT * FROM ticket WHERE title ILIKE %s ORDER BY id DESC',
                          ('%' + q + '%',)).fetchall()


@app.post('/api/tickets', status_code=201)
def create(t: Ticket):
    with connect() as db:
        return db.execute('INSERT INTO ticket(title,status) VALUES (%s,%s) RETURNING *',
                          (t.title.strip(), t.status)).fetchone()


@app.put('/api/tickets/{number}')
def edit(number: int, t: Ticket):
    with connect() as db:
        row = db.execute('UPDATE ticket SET title=%s,status=%s WHERE id=%s RETURNING *',
                         (t.title.strip(), t.status, number)).fetchone()
        if not row:
            raise HTTPException(404)
        return row


@app.delete('/api/tickets/{number}')
def remove(number: int):
    with connect() as db:
        if not db.execute('DELETE FROM ticket WHERE id=%s', (number,)).rowcount:
            raise HTTPException(404)
        return {'deleted': number}
