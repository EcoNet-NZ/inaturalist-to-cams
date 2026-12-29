#  ====================================================================
#  Copyright 2026 EcoNet.NZ
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#  ====================================================================

import copy
import importlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from inat_to_cams import config, inaturalist_observation
from inat_to_cams.translator import INatToCamsTranslator


INVALID_URL_WARNING = '(INVALID URL DETECTED - see iNaturalist link for full notes)'


def _make_inat_observation(description):
    observation = inaturalist_observation.iNatObservation()
    observation.id = 12345
    observation.location = inaturalist_observation.iNatPoint(174.7628175, -41.2920666)
    observation.taxon_lineage = [160697]
    observation.observed_on = '2025-03-12T12:00:00'
    observation.quality_grade = 'casual'
    observation.description = description
    return observation


class NotesTruncationTranslatorTests(unittest.TestCase):
    def setUp(self):
        self.translator = INatToCamsTranslator()

    def test_schema_notes_field_limit_is_3000(self):
        notes_schema = config.cams_schema['Visits_Table']['description']
        self.assertEqual(notes_schema['name'], 'Notes')
        self.assertEqual(notes_schema['type'], 'String')
        self.assertEqual(notes_schema['length'], 3000)

    def test_none_and_empty_descriptions_are_preserved(self):
        none_feature = self.translator.translate(_make_inat_observation(None), None)
        self.assertIsNone(none_feature.latest_weed_visit.notes)

        empty_feature = self.translator.translate(_make_inat_observation(''), None)
        self.assertEqual(empty_feature.latest_weed_visit.notes, '')

    def test_notes_at_exact_limit_are_not_truncated(self):
        description = 'a' * 3000
        feature = self.translator.translate(_make_inat_observation(description), None)
        self.assertEqual(len(feature.latest_weed_visit.notes), 3000)
        self.assertEqual(feature.latest_weed_visit.notes, description)
        self.assertFalse(feature.latest_weed_visit.notes.endswith('...'))

    def test_notes_over_limit_are_truncated_to_3000_characters(self):
        for raw_length in (3001, 3500):
            with self.subTest(raw_length=raw_length):
                description = 'a' * raw_length
                feature = self.translator.translate(_make_inat_observation(description), None)
                notes = feature.latest_weed_visit.notes
                self.assertEqual(len(notes), 3000)
                self.assertEqual(notes, ('a' * 2997) + '...')

    def test_notes_expanding_past_limit_after_sanitise_html_are_truncated(self):
        short_invalid_link = '<a href="http://a.nz/x=1">x</a>'
        description = ('a' * 2960) + short_invalid_link
        self.assertLess(len(description), 3000)
        self.assertGreater(len(INatToCamsTranslator.sanitiseHTML(description)), 3000)

        feature = self.translator.translate(_make_inat_observation(description), None)
        notes = feature.latest_weed_visit.notes
        self.assertEqual(len(notes), 3000)
        self.assertTrue(notes.endswith('...'))
        self.assertTrue(notes.startswith(('a' * 2960) + '(INVALID URL DETECTED'))
        self.assertNotIn('<a href=', notes)

    def test_notes_shrinking_below_limit_after_sanitise_html_are_not_truncated(self):
        long_google_maps_link = (
            '<a href="https://www.google.co.nz/maps/@-36.870013,174.8628706,'
            '3a,21.3y,172.22h,83.33t/data=!3m6!1e1!3m4!1sWNeFx4TNIV6kKLgalvaGuA!'
            '2e0!7i13312!8i6656!6m1!1e1">Street View - Nov 2015</a>'
        )
        description = ('a' * 2900) + long_google_maps_link
        self.assertGreater(len(description), 3000)

        feature = self.translator.translate(_make_inat_observation(description), None)
        notes = feature.latest_weed_visit.notes
        expected = ('a' * 2900) + INVALID_URL_WARNING
        self.assertEqual(len(notes), len(expected))
        self.assertLessEqual(len(notes), 3000)
        self.assertEqual(notes, expected)

    def test_invalid_html_link_straddling_limit_is_sanitised_before_truncation(self):
        invalid_link = '<a href="https://www.otherplace.co.nz/@-aw,wor.d/data=,1!23">Street View - Nov 2015</a>'
        description = ('a' * 2990) + invalid_link
        self.assertGreater(len(description), 3000)

        feature = self.translator.translate(_make_inat_observation(description), None)
        notes = feature.latest_weed_visit.notes
        self.assertEqual(len(notes), 3000)
        self.assertEqual(notes, (('a' * 2990) + INVALID_URL_WARNING)[:2997] + '...')
        self.assertNotIn('<a href=', notes)

    def test_valid_html_link_under_limit_is_preserved(self):
        description = '<a href="http://www.madeup.com">words words</a>'
        feature = self.translator.translate(_make_inat_observation(description), None)
        self.assertEqual(feature.latest_weed_visit.notes, description)

    def test_truncate_string_helper_handles_boundary_lengths(self):
        self.assertIsNone(INatToCamsTranslator.truncate_string(None, 10))
        self.assertEqual(INatToCamsTranslator.truncate_string('', 10), '')
        self.assertEqual(INatToCamsTranslator.truncate_string('abcd', 4), 'abcd')
        self.assertEqual(INatToCamsTranslator.truncate_string('abcde', 4), 'a...')
        self.assertEqual(INatToCamsTranslator.truncate_string('abcde', 3), 'abc')


class CamsWriterNotesTruncationTests(unittest.TestCase):
    def _load_cams_writer_with_mock_connection(self):
        fake_connection = MagicMock()
        fake_connection.add_weed_location_layer_row.return_value = ('guid-1', 101)
        fake_connection.table.edit_features.return_value = {
            'addResults': [{'success': True}],
            'updateResults': [{'success': True}],
        }

        fake_interface = types.ModuleType('inat_to_cams.cams_interface')
        fake_interface.connection = fake_connection
        fake_reader_module = types.ModuleType('inat_to_cams.cams_reader')
        fake_reader_instance = MagicMock()
        fake_reader_module.CamsReader = MagicMock(return_value=fake_reader_instance)

        saved_modules = {}
        for name in ('inat_to_cams.cams_interface', 'inat_to_cams.cams_reader', 'inat_to_cams.cams_writer'):
            if name in sys.modules:
                saved_modules[name] = sys.modules[name]

        def restore():
            for name in ('inat_to_cams.cams_interface', 'inat_to_cams.cams_reader', 'inat_to_cams.cams_writer'):
                sys.modules.pop(name, None)
            sys.modules.update(saved_modules)

        self.addCleanup(restore)

        sys.modules['inat_to_cams.cams_interface'] = fake_interface
        sys.modules['inat_to_cams.cams_reader'] = fake_reader_module
        sys.modules.pop('inat_to_cams.cams_writer', None)
        cams_writer = importlib.import_module('inat_to_cams.cams_writer')
        return cams_writer.CamsWriter(), fake_connection, fake_reader_instance

    def test_writer_get_entry_truncates_notes_to_3000_characters(self):
        writer, _, _ = self._load_cams_writer_with_mock_connection()

        field_name, value = writer.get_entry('Visits_Table', 'description', 'a' * 3050)
        self.assertEqual(field_name, 'Notes')
        self.assertEqual(len(value), 3000)
        self.assertEqual(value, ('a' * 2997) + '...')

        field_name, exact_value = writer.get_entry('Visits_Table', 'description', 'a' * 3000)
        self.assertEqual(field_name, 'Notes')
        self.assertEqual(len(exact_value), 3000)
        self.assertEqual(exact_value, 'a' * 3000)

    def test_resync_with_long_notes_does_not_rewrite_unchanged_visit(self):
        writer, fake_connection, fake_reader = self._load_cams_writer_with_mock_connection()
        translator = INatToCamsTranslator()

        cases = [
            ('plain_over_3000', 'a' * 3050),
            ('expands_over_3000_after_sanitise', ('a' * 2960) + '<a href="http://a.nz/x=1">x</a>'),
        ]

        for label, description in cases:
            with self.subTest(case=label):
                fake_connection.reset_mock()
                fake_connection.add_weed_location_layer_row.return_value = ('guid-1', 101)
                fake_connection.table.edit_features.return_value = {
                    'addResults': [{'success': True}],
                    'updateResults': [{'success': True}],
                }

                # Initial sync: record does not exist yet in CAMS.
                fake_reader.read_observation.return_value = None
                initial_feature = translator.translate(_make_inat_observation(description), None)
                with patch.object(writer, 'write_summary_log'):
                    global_id = writer.write_observation(initial_feature)

                self.assertEqual(global_id, 'guid-1')
                fake_connection.table.edit_features.assert_called_once()
                written_notes = fake_connection.table.edit_features.call_args.kwargs['adds'][0]['attributes']['Notes']
                self.assertEqual(len(written_notes), 3000)
                self.assertTrue(written_notes.endswith('...'))

                # Build the stored CAMS feature as CamsReader would read it back.
                stored_feature = copy.deepcopy(initial_feature)
                stored_feature.weed_location.global_id = 'guid-1'
                stored_feature.weed_location.object_id = 101
                stored_feature.latest_weed_visit.object_id = 202
                stored_feature.latest_weed_visit.notes = written_notes

                # Subsequent sync with the same observation should be a no-op.
                fake_connection.reset_mock()
                fake_reader.read_observation.return_value = stored_feature
                resync_feature = translator.translate(_make_inat_observation(description), None)
                with patch.object(writer, 'write_summary_log'):
                    resync_result = writer.write_observation(resync_feature)

                self.assertIsNone(resync_result)
                fake_connection.table.edit_features.assert_not_called()
                fake_connection.update_weed_location_layer_row.assert_not_called()


if __name__ == '__main__':
    unittest.main()
