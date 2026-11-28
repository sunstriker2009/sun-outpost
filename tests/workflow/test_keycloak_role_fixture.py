"""Exercise fixture isolation and cleanup without starting another Keycloak server."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('mapping', Path(__file__).parents[1] / 'integration/keycloak_master_role_mapping.py')
mapping = importlib.util.module_from_spec(SPEC)
with patch.dict(os.environ, ORYVA_TEST_KEYCLOAK_ADMIN='ci-admin', ORYVA_TEST_KEYCLOAK_PASSWORD='fixture-only'):
    SPEC.loader.exec_module(mapping)


class Realm:
    def __init__(self):
        self.users = {}
        self.members = []
        self.deleted = []
        self.refuse_delete = False

    def request(self, path, method='GET', data=None, token=None, content_type='application/json'):
        if path.endswith('/roles/master'):
            return 200, {}, {'id': 'master-role', 'name': 'master'}
        if path.endswith('/roles/master/users'):
            return 200, {}, list(self.members)
        if '/users?username=' in path:
            username = path.split('username=', 1)[1].split('&', 1)[0]
            return 200, {}, [user for user in self.users.values() if user['username'] == username]
        if method == 'DELETE':
            identifier = path.rsplit('/', 1)[1]
            if self.refuse_delete:
                raise RuntimeError('delete rejected')
            del self.users[identifier]
            self.members = [u for u in self.members if u['id'] != identifier]
            self.deleted.append(identifier)
            return 204, {}, None
        raise AssertionError(f'Unexpected fixture call: {method} {path}')

    def add(self, username, master=False):
        identifier = 'id-' + username
        user = {'id': identifier, 'username': username}
        self.users[identifier] = user
        if master:
            self.members.append(user)
        return identifier


class FixtureTests(unittest.TestCase):
    def run_main(self, realm, exercise):
        with patch.object(mapping, 'request', side_effect=realm.request), \
                patch.object(mapping, 'token', return_value='fixture-token'), \
                patch.object(mapping, 'exercise_mapping', side_effect=exercise):
            mapping.main()

    def test_success_cleans_both_test_identities_and_master_membership(self):
        realm = Realm()
        def exercise(*args):
            realm.add(mapping.FIXTURE_USERNAMES[0], master=True)
            realm.add(mapping.FIXTURE_USERNAMES[1])
        self.run_main(realm, exercise)
        self.assertEqual(realm.users, {})
        self.assertEqual(realm.members, [])
        self.assertEqual(len(realm.deleted), 2)

    def test_partial_failure_still_cleans_created_identity(self):
        realm = Realm()
        def exercise(*args):
            realm.add(mapping.FIXTURE_USERNAMES[0], master=True)
            raise AssertionError('original mapping assertion failed')
        with self.assertRaisesRegex(AssertionError, 'original mapping assertion failed'):
            self.run_main(realm, exercise)
        self.assertEqual(realm.users, {})
        self.assertEqual(realm.members, [])

    def test_failure_before_creation_retains_original_failure(self):
        realm = Realm()
        with self.assertRaisesRegex(RuntimeError, 'test failed'):
            self.run_main(realm, lambda *args: (_ for _ in ()).throw(RuntimeError('test failed')))
        self.assertEqual(realm.deleted, [])

    def test_preexisting_fixture_identity_is_rejected_without_deletion(self):
        for username in mapping.FIXTURE_USERNAMES:
            realm = Realm()
            identifier = realm.add(username)
            with self.assertRaisesRegex(AssertionError, 'Unexpected existing'):
                self.run_main(realm, lambda *args: self.fail('test must not start'))
            self.assertIn(identifier, realm.users)
            self.assertEqual(realm.deleted, [])

    def test_preexisting_master_is_rejected_without_deletion(self):
        realm = Realm()
        realm.add('existing-master', master=True)
        with self.assertRaisesRegex(AssertionError, 'no master members'):
            self.run_main(realm, lambda *args: self.fail('test must not start'))
        self.assertEqual(realm.deleted, [])

    def test_cleanup_failure_fails_the_step(self):
        realm = Realm()
        realm.refuse_delete = True
        with self.assertRaisesRegex(RuntimeError, 'delete rejected'):
            self.run_main(realm, lambda *args: realm.add(mapping.FIXTURE_USERNAMES[0], master=True))

    def test_unrelated_identities_are_not_deleted(self):
        realm = Realm()
        other = realm.add('unrelated-test-identity')
        self.run_main(realm, lambda *args: realm.add(mapping.FIXTURE_USERNAMES[0], master=True))
        self.assertEqual(set(realm.users), {other})
        self.assertNotIn(other, realm.deleted)
