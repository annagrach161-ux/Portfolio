import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import db
import pytest
from datetime import date, timedelta
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

def make_pdf(path):
    writer = PdfWriter()
    page = writer.add_blank_page(300, 300)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject(); stream.set_data(b'BT /F1 12 Tf 20 200 Td (Hello writer studio) Tj ET')
    page[NameObject('/Contents')] = writer._add_object(stream)
    writer.write(path)

def test_pdf_chapter(tmp_path):
    path = tmp_path / 'chapter.pdf'; make_pdf(path)
    conn = db.connect(tmp_path / 'test.db')
    uid = db.register_user(conn, 'testuser', 'password1', 'password1')
    book = db.create_book(conn, uid, 'Book', '', 1000, date.today()+timedelta(days=30))
    cid = db.save_chapter(conn, book, 'PDF chapter', 100, file=path)
    chapter = db.get_chapter(conn, book, cid)
    assert 'Hello writer studio' in db.read_text_file(path)
    assert chapter['text_words'] == 3
    conn.close()

def test_invalid(tmp_path):
    path = tmp_path / 'bad.pdf'; path.write_bytes(b'bad')
    with pytest.raises(db.FormError): db.read_text_file(path)

def test_empty(tmp_path):
    path = tmp_path / 'empty.pdf'; w = PdfWriter(); w.add_blank_page(300,300); w.write(path)
    with pytest.raises(db.FormError, match='нет извлекаемого'): db.read_text_file(path)

def test_failed_edit_preserves_chapter(tmp_path, conn):
    uid=db.register_user(conn,'tester','password1','password1')
    book=db.create_book(conn,uid,'Book','',1000,date.today()+timedelta(days=30))
    cid=db.save_chapter(conn,book,'Original',100)
    bad=tmp_path/'bad.pdf'; bad.write_bytes(b'bad')
    with pytest.raises(db.FormError): db.save_chapter(conn,book,'Changed',200,cid,file=bad)
    assert db.get_chapter(conn,book,cid)['title']=='Original'
