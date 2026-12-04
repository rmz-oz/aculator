
import os
import random

from locust import HttpUser, between, tag, task
from locust.exception import StopUser


def _ids(name, default):
    """IDs from the environment, comma separated, for a database fake_data did not fill first."""
    value = os.environ.get(name)
    return [int(i) for i in value.split(",")] if value else default


# The defaults are what `fake_data --students 400 --years 10 --seed 42`
# creates on a fresh database, before any other account.
STUDENT_IDS = _ids("LOCUST_STUDENT_IDS", list(range(1, 11)))
OFFERING_IDS = _ids("LOCUST_OFFERING_IDS", [154, 153, 156, 151, 160, 152, 157, 146, 142, 145])


class AculatorUser(HttpUser):

    wait_time = between(1, 3)

    def on_start(self):
        username = os.environ["LOCUST_USERNAME"]
        password = os.environ["LOCUST_PASSWORD"]

        with self.client.get(
            "/accounts/login/",
            name="Login page",
            catch_response=True,
        ) as response:
            csrf_token = self.client.cookies.get("csrftoken")
            page_ok = response.status_code == 200 and bool(csrf_token)
            if not page_ok:
                response.failure("Login page unavailable")
        # Outside the block: an exception inside it would drop the failure.
        if not page_ok:
            raise StopUser()

        with self.client.post(
            "/accounts/login/",
            data={
                "username": username,
                "password": password,
                "csrfmiddlewaretoken": csrf_token,
            },
            headers={
                "Referer": f"{self.host}/accounts/login/"
            },
            name="Login",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            logged_in = response.status_code == 302 and bool(self.client.cookies.get("sessionid"))
            if not logged_in:
                response.failure("Login failed")
        if not logged_in:
            raise StopUser()

    @tag("profile")
    @task
    def student_profile(self):
        student_id = random.choice(STUDENT_IDS)

        with self.client.get(
            f"/students/{student_id}/profile/",
            name="Student Profile",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure("Student profile unavailable")

    @tag("report")
    @task
    def course_report(self):
        offering_id = random.choice(OFFERING_IDS)

        with self.client.get(
            f"/offerings/{offering_id}/report/",
            name="Course Report",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure("Course report unavailable")
