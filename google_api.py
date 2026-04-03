import os.path
from datetime import datetime, timezone

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ['https://www.googleapis.com/auth/tasks']


class GoogleTasksHandler:
    def __init__(self, credentials_path='credentials.json', token_path='token.json'):
        self.credentials_path = credentials_path
        self.token_path = token_path
        self.service = self._authenticate()
        self.tasklist_id = self._get_or_create_mind_interface_list()

    def _authenticate(self):
        creds = None
        if os.path.exists(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.credentials_path):
                    raise FileNotFoundError(
                        f"Please provide '{self.credentials_path}' from Google Cloud Console."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_path, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(self.token_path, 'w') as token:
                token.write(creds.to_json())

        try:
            return build('tasks', 'v1', credentials=creds)
        except HttpError as err:
            print(f"An error occurred: {err}")
            return None

    def _get_or_create_mind_interface_list(self):
        if not self.service:
            return None

        try:
            results = self.service.tasklists().list().execute()
            items = results.get('items', [])

            for item in items:
                if item['title'] == 'Mind Interface':
                    return item['id']

            new_list = self.service.tasklists().insert(body={'title': 'Mind Interface'}).execute()
            return new_list['id']
        except Exception as e:
            print(f"Error managing task lists: {e}")
            return None

    def create_task(self, title, notes=None, due=None):
        if not self.tasklist_id or not self.service:
            return None

        task = {
            'title': title,
            'notes': notes,
            'due': due
        }
        return self.service.tasks().insert(tasklist=self.tasklist_id, body=task).execute()

    def update_task_due(self, task_id, due_utc: datetime):
        """Set task due time (RFC 3339 UTC). Returns updated task or None."""
        if not self.service or not self.tasklist_id:
            return None
        if due_utc.tzinfo is None:
            due_utc = due_utc.replace(tzinfo=timezone.utc)
        due_utc = due_utc.astimezone(timezone.utc)
        due_rfc3339 = due_utc.strftime('%Y-%m-%dT%H:%M:%S.000Z')
        try:
            task = self.service.tasks().get(tasklist=self.tasklist_id, task=task_id).execute()
            task['due'] = due_rfc3339
            return self.service.tasks().update(tasklist=self.tasklist_id, task=task_id, body=task).execute()
        except Exception as e:
            print(f"Error setting due on task {task_id}: {e}")
            return None

    def update_task_status(self, task_id, status='completed'):
        if not self.service or not self.tasklist_id:
            return None

        try:
            task = self.service.tasks().get(tasklist=self.tasklist_id, task=task_id).execute()
            task['status'] = status
            return self.service.tasks().update(tasklist=self.tasklist_id, task=task_id, body=task).execute()
        except Exception as e:
            print(f"Error updating task {task_id}: {e}")
            return None
