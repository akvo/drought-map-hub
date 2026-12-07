"""Reviewers-tree endpoint tests (DIH-10).

Adapted from REF: "Technical Working Group" is the reviewer's ``organization``
FK in the hub (there is no technical_working_group field), so reviewers are
grouped by organization and the group ``value`` is ``twg-<organization_id>``.
"""
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from api.v1.v1_users.models import SystemUser, UserRoleTypes
from api.v1.v1_setup.models import Organization


class ReviewersTreeEndpointTestCase(APITestCase):
    def setUp(self):
        self.org = Organization.objects.create(name="Org Alpha", is_twg=True)
        self.other_org = Organization.objects.create(
            name="Org Beta", is_twg=True
        )

        self.admin_user = SystemUser.objects.create_superuser(
            email="admin@test.com",
            password="Password123!",
            name="Admin User",
            role=UserRoleTypes.admin,
            email_verified=True,
        )
        self.client.force_authenticate(user=self.admin_user)

        self.reviewer_org = SystemUser.objects._create_user(
            email="org_rev@test.com",
            password="Password123!",
            name="Org Reviewer",
        )
        self.reviewer_org.role = UserRoleTypes.reviewer
        self.reviewer_org.email_verified = True
        self.reviewer_org.organization = self.org
        self.reviewer_org.save()

        self.reviewer_unassigned = SystemUser.objects._create_user(
            email="unassigned_rev@test.com",
            password="Password123!",
            name="Unassigned Reviewer",
        )
        self.reviewer_unassigned.role = UserRoleTypes.reviewer
        self.reviewer_unassigned.email_verified = True
        self.reviewer_unassigned.organization = None
        self.reviewer_unassigned.save()

        self.url = reverse("reviewer-tree", kwargs={"version": "v1"})

    def test_get_reviewers_tree_grouped_correctly(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.json()

        org_group = next(
            (g for g in data if g["value"] == f"twg-{self.org.id}"), None
        )
        self.assertIsNotNone(org_group)
        self.assertEqual(org_group["title"], "Org Alpha")
        self.assertFalse(org_group["selectable"])

        reviewer_node = next(
            (
                c
                for c in org_group["children"]
                if c["value"] == self.reviewer_org.id
            ),
            None,
        )
        self.assertIsNotNone(reviewer_node)
        self.assertEqual(reviewer_node["title"], self.reviewer_org.name)
        self.assertEqual(reviewer_node["subtitle"], self.reviewer_org.email)
        self.assertTrue(reviewer_node["email_verified"])
        self.assertTrue(reviewer_node["selectable"])

        unassigned_group = next(
            (g for g in data if g["value"] == "twg-unassigned"), None
        )
        self.assertIsNotNone(unassigned_group)
        self.assertEqual(unassigned_group["title"], "Unassigned")
        self.assertFalse(unassigned_group["selectable"])

        reviewer_un_node = next(
            (
                c
                for c in unassigned_group["children"]
                if c["value"] == self.reviewer_unassigned.id
            ),
            None,
        )
        self.assertIsNotNone(reviewer_un_node)
        self.assertEqual(
            reviewer_un_node["title"], self.reviewer_unassigned.name
        )
        self.assertTrue(reviewer_un_node["selectable"])

        # An organization with no reviewers produces no group.
        empty_group = next(
            (g for g in data if g["value"] == f"twg-{self.other_org.id}"),
            None,
        )
        self.assertIsNone(empty_group)


class ReviewersTreeAccessTestCase(APITestCase):
    """Who may read the reviewer roster.

    Widened from IsAdmin to IsAdmin | IsReviewer: a reviewer needs the roster
    to forward a brief, and an admin must not lose the start-publication
    picker. The gate is on ROLE, not organization membership.
    """

    def setUp(self):
        self.url = reverse("reviewer-tree", kwargs={"version": "v1"})

    def _user(self, email, role):
        return SystemUser.objects.create(
            email=email, name=email, role=role
        )

    def test_anonymous_is_rejected(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_reviewer_may_read_the_roster(self):
        self.client.force_authenticate(
            user=self._user("reviewer@test.com", UserRoleTypes.reviewer)
        )
        self.assertEqual(
            self.client.get(self.url).status_code, status.HTTP_200_OK
        )

    def test_admin_keeps_access(self):
        self.client.force_authenticate(
            user=self._user("plain_admin@test.com", UserRoleTypes.admin)
        )
        self.assertEqual(
            self.client.get(self.url).status_code, status.HTTP_200_OK
        )

    def test_observer_is_rejected(self):
        self.client.force_authenticate(
            user=self._user("observer@test.com", UserRoleTypes.observer)
        )
        self.assertEqual(
            self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN
        )
