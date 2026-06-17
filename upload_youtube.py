import os
import json
import pickle
import sys

from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload"
]

# ---------------- AUTH ----------------
def get_youtube_service():
    creds = None

    token_path = os.path.join(os.getcwd(), "token.pickle")

    with open(token_path, "rb") as f:
        creds = pickle.load(f)

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())

        with open(token_path, "wb") as f:
            pickle.dump(creds, f)

    return build(
        "youtube",
        "v3",
        credentials=creds
    )


# ---------------- LOAD TITLE ----------------
def load_title(folder):
    selection_file = os.path.join(folder, "selection.json")

    if os.path.exists(selection_file):
        with open(selection_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        person = data.get("person", "")
        idea = data.get("idea", "")

        return f"{person} - {idea}"[:100]

    return os.path.basename(folder)


# ---------------- UPLOAD VIDEO ----------------
def upload_video(youtube, video_path, title, description=""):
    request = youtube.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": title,
                "description": description,
                "categoryId": "24"
            },
            "status": {
                "privacyStatus": "private"
            }
        },
        media_body=MediaFileUpload(video_path, resumable=True)
    )

    response = request.execute()
    return response["id"]


# ---------------- SET THUMBNAIL ----------------
def upload_thumbnail(youtube, video_id, thumbnail_path):
    youtube.thumbnails().set(
        videoId=video_id,
        media_body=MediaFileUpload(thumbnail_path)
    ).execute()


# ---------------- FIND VIDEO FOLDERS (BATCH INPUT) ----------------
def find_video_folders(run_folder):
    folders = []

    for root, _, files in os.walk(run_folder):
        if "final_video.mp4" in files and "thumbnail.jpg" in files:
            folders.append(root)

    return sorted(folders)


# ---------------- MAIN ----------------
if __name__ == "__main__":

    run_folder = sys.argv[1]   # 👈 batch input

    folders = find_video_folders(run_folder)

    if not folders:
        raise FileNotFoundError("No videos found.")

    youtube = get_youtube_service()

    print(f"Found {len(folders)} videos")

    for folder in folders:

        try:
            video_path = os.path.join(folder, "final_video.mp4")
            thumbnail_path = os.path.join(folder, "thumbnail.jpg")

            title = load_title(folder)

            print(f"\nUploading: {title}")

            video_id = upload_video(
                youtube,
                video_path,
                title
            )

            upload_thumbnail(
                youtube,
                video_id,
                thumbnail_path
            )

            print(f"Uploaded successfully: {video_id}")

        except Exception as e:
            print(f"Failed: {folder}")
            print(e)

    print("\nDONE")