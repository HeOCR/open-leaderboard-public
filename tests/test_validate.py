import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from re import escape

from approve import main as review, row
from openlb import config
from openlb.validate import Refused, check_form, unpack


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.form = dict(name='Reader', version='1', type='open', run='local',
                         trained={'modern': 'no'}, settings='command: reader', by='Example', consent=True)

    def test_all_three_training_declarations_are_accepted(self):
        for declaration in ('yes', 'no', 'unknown'):
            trained = {'modern': declaration}
            with self.subTest(declaration=declaration):
                checked = check_form({**self.form, 'trained': trained}, ['modern'])
                self.assertEqual(checked['trained'], trained)
                self.assertTrue(checked['consent'])

    def test_declaration_and_consent_are_mandatory(self):
        for field, value in [('trained', {}), ('trained', {'modern': 'maybe'}),
                             ('trained', {'other': 'no'}), ('consent', False),
                             ('by', ''), ('settings', '')]:
            with self.subTest(field=field, value=value), self.assertRaises(Refused):
                check_form({**self.form, field: value}, ['modern'])

    def test_public_row_uses_the_declaration_on_the_scored_record(self):
        form = {**self.form, 'params': None}
        system = dict(id='reader-1', form=form, created='2026-12-01')
        record = dict(cer_percent=0.1, scorer_version='test', bench_commit='test',
                      dataset_revision='test', manifest_sha256='test', headline_view='filtered',
                      training_declaration='yes')
        self.assertEqual(row(system, {'modern': record})['trained'], {'modern': 'yes'})

    def test_approve_refuses_while_publication_is_closed(self):
        with patch.object(config, 'PUBLICATION_APPROVED', False), \
                self.assertRaisesRegex(SystemExit, 'Publication is closed'):
            review(['approve', 'reader-1'])

    def test_missing_is_empty_and_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / 'in.zip', 'w') as z:
                z.writestr('results/', '')
                z.writestr('results/a.txt', 'hello')
            missing = []
            unpack(root / 'in.zip', root / 'out', ['a.txt', 'b.txt'], missing)
            self.assertEqual(missing, ['b.txt'])
            self.assertEqual((root / 'out/a.txt').read_text(), 'hello')
            self.assertEqual((root / 'out/b.txt').read_bytes(), b'')

    def test_refuses_extra_files_before_extracting(self):
        for extra in ('metadata.json', 'results/metadata.json', 'notes.md',
                      '.DS_Store', '__MACOSX/._a.txt'):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with zipfile.ZipFile(root / 'in.zip', 'w') as z:
                    z.writestr('a.txt', 'hello')
                    z.writestr(extra, 'extra')
                with self.assertRaisesRegex(Refused, rf'Unexpected files in the ZIP: .*{escape(extra)}'):
                    unpack(root / 'in.zip', root / 'out', ['a.txt'])
                self.assertFalse((root / 'out').exists())

    def test_refuses_unknown_duplicate_and_non_utf8(self):
        for entries in [[('other.txt', b'x')], [('a.txt', b'x'), ('a.txt', b'y')], [('a.txt', b'\xff')], [('../a.txt', b'x')]]:
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with zipfile.ZipFile(root / 'in.zip', 'w') as z:
                    for name, data in entries:
                        z.writestr(name, data)
                with self.assertRaises(Refused):
                    unpack(root / 'in.zip', root / 'out', ['a.txt'])

if __name__ == '__main__':
    unittest.main()
