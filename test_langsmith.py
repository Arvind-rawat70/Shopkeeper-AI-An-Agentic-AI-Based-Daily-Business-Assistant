import os
from dotenv import load_dotenv
from langsmith import Client

load_dotenv(override=True)

client = Client(
    api_key=os.getenv("LANGSMITH_API_KEY"),
    api_url=os.getenv("LANGSMITH_ENDPOINT")
)

try:
    projects = list(client.list_projects(limit=5))

    print("LangSmith connected successfully!")

    for project in projects:
        print("Project:", project.name)

except Exception as e:
    print("Error:", e)