
import os
import random

from locust import HttpUser, between, task
from locust.exception import StopUser

STUDENT_IDS = list(range(1, 11))

OFFERING_IDS = [
    154, 153, 156, 151, 160,
    152, 157, 146, 142, 145,
]


class AculatorUser(HttpUser):

    wait_time = between(1, 3)

    def on_start(self):
        username = os.environ["LOCUST_USERNAME"]
        password = os.environ["LOCUST_PASSWORD"]

        response = self.client.get(
            "/accounts/login/",
            name="Login page",
        )

        csrf_token = self.client.cookies.get("csrftoken")

        if response.status_code != 200 or not csrf_token:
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
            if (
                response.status_code != 302
                or not self.client.cookies.get("sessionid")
            ):
                response.failure("Login failed")
                raise StopUser()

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
