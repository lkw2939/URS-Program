import io
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from word_fixtures import word_document
from test_workspace import pdf
from urs.word_source import capabilities, converter, to_pdf
from urs.workspace import AccessDenied, Workspace


class WordSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.word = word_document()
        # A real local conversion is required; a text-only mock would miss drawings.
        cls.converted = to_pdf(cls.word, '.docx')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.w = Workspace(Path(self.tmp.name) / 'fixture.sqlite')
        self.w.add_user('alice', 'synthetic-word-password-123')
        self.project = self.w.create_project('alice', 'synthetic Word fixture')

    def test_real_docx_conversion_preserves_table_text_image_and_pdf_route(self):
        doc = self.w.upload('alice', self.project, '요구사항.docx', self.word)
        row = self.w.original('alice', doc)
        self.assertEqual(row['name'], '요구사항.pdf')
        reader = PdfReader(io.BytesIO(row['original']))
        self.assertIn('120 mm', reader.pages[0].extract_text())
        self.assertIn('5 pieces', reader.pages[0].extract_text())
        self.assertTrue(reader.pages[0].images)
        source = self.w.uploaded_source('alice', doc)
        self.assertEqual(source['payload'], self.word)
        self.assertEqual(source['name'], '요구사항.docx')
        self.assertEqual(self.w.documents('alice', self.project)[0]['source_format'], 'docx')
        self.assertTrue(self.w.status('alice', doc)['stages'][0]['passed'])
        with self.assertRaises(AccessDenied): self.w.uploaded_source('bob', doc)
        for sql in ['UPDATE word_sources SET name=? WHERE document=?', 'DELETE FROM word_sources WHERE document=?']:
            with self.assertRaises(sqlite3.IntegrityError), self.w.workflow.connect() as db:
                db.execute(sql, ('changed', doc) if sql.startswith('UPDATE') else (doc,))
        restored = Workspace(self.w.workflow.path)
        self.assertEqual(restored.uploaded_source('alice', doc)['payload'], self.word)

    def test_real_legacy_doc_is_converted_and_original_preserved(self):
        root = Path(self.tmp.name)
        source = root / 'fixture.docx';source.write_bytes(self.word)
        out = root / 'legacy';out.mkdir()
        result = subprocess.run([converter(), '-env:UserInstallation=' + (root / 'profile').as_uri(), '--headless', '--convert-to', 'doc:MS Word 97', '--outdir', str(out), str(source)], capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0)
        legacy = (out / 'fixture.doc').read_bytes()
        doc = self.w.upload('alice', self.project, 'old.doc', legacy)
        self.assertEqual(self.w.uploaded_source('alice', doc)['payload'], legacy)
        self.assertTrue(self.w.original('alice', doc)['original'].startswith(b'%PDF-'))

    def test_existing_pdf_remains_byte_identical(self):
        content = pdf()
        doc = self.w.upload('alice', self.project, 'existing.pdf', content)
        self.assertEqual(self.w.original('alice', doc)['original'], content)
        self.assertEqual(self.w.uploaded_source('alice', doc)['payload'], content)
        self.assertIsNone(self.w.documents('alice', self.project)[0]['source_format'])

    def test_bad_word_missing_converter_timeout_failure_have_no_partial_document(self):
        for name, content in [('bad.docx', b'not word'), ('bad.doc', self.word), ('bad.txt', self.word)]:
            with self.assertRaises(ValueError): self.w.upload('alice', self.project, name, content)
        with patch('urs.word_source.converter', return_value=None):
            self.assertFalse(capabilities()['word_available'])
            self.assertEqual(capabilities()['extensions'], ['.pdf', '.docx', '.doc'])
            with self.assertRaisesRegex(ValueError, 'LibreOffice'): self.w.upload('alice', self.project, 'valid.docx', self.word)
        with patch('urs.word_source.subprocess.run', side_effect=subprocess.TimeoutExpired('soffice', 120)):
            with self.assertRaisesRegex(ValueError, '120초'): self.w.upload('alice', self.project, 'valid.docx', self.word)
        with patch('urs.word_source.subprocess.run', return_value=subprocess.CompletedProcess([], 1)):
            with self.assertRaisesRegex(ValueError, '변환하지 못했습니다'): self.w.upload('alice', self.project, 'valid.docx', self.word)
        with patch('urs.word_source.to_pdf', return_value=b'bad pdf'):
            with self.assertRaises(ValueError): self.w.upload('alice', self.project, 'valid.docx', self.word)
        self.assertEqual(self.w.documents('alice', self.project), [])
        with self.w.workflow.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM word_sources').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0], 0)

    def test_backup_restores_word_and_pdf_without_mutating_source(self):
        from urs.backup import backup_database, restore_database
        doc = self.w.upload('alice', self.project, 'source.docx', self.word)
        pdf_bytes = self.w.original('alice', doc)['original']
        root = Path(self.tmp.name)
        backup_database(self.w.workflow.path, root / 'backup.sqlite')
        restore_database(root / 'backup.sqlite', root / 'restored.sqlite')
        restored = Workspace(root / 'restored.sqlite')
        self.assertEqual(restored.uploaded_source('alice', doc)['payload'], self.word)
        self.assertEqual(restored.original('alice', doc)['original'], pdf_bytes)
        self.assertEqual(self.w.uploaded_source('alice', doc)['payload'], self.word)

    def test_other_owner_rejected_before_conversion(self):
        with patch('urs.word_source.to_pdf', side_effect=AssertionError('must check access first')):
            with self.assertRaises(AccessDenied): self.w.upload('bob', self.project, 'valid.docx', self.word)


if __name__ == '__main__': unittest.main()
