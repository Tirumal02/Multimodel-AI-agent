import base64
import inspect
import requests
from apis import user_tokens
from PIL import Image
from io import BytesIO
from pathlib import Path
from openai import OpenAI
from dotenv import load_dotenv
from langchain.tools import tool
from transformers import pipeline
from supermemory import AsyncSupermemory
from langchain_tavily import TavilySearch

load_dotenv(override=True)
llm_client = OpenAI()
super_client = AsyncSupermemory()

GENERATED_IMAGE_PATH = Path(__file__).resolve().parent / "generated.png"
summarizer = pipeline(
    "text2text-generation",
    model="google/flan-t5-base"
)

@tool
def web_search(query):
    """Performs a web search using the TavilySearch tool."""
    try:
        search_tool = TavilySearch(max_results=5, include_images=True)
        results = search_tool.invoke({"query": query})
        return results
    except Exception as e:
        return f"Error performing web search: {e}"

@tool
def image_generation(prompt):
    """Generates an image based on the given prompt using the OpenAI image model."""
    try:
        result = llm_client.images.generate(
            model="gpt-image-1.5",
            prompt=prompt,
            size="auto"
        )

        image_base64 = result.data[0].b64_json
        image_bytes = base64.b64decode(image_base64)

        image = Image.open(BytesIO(image_bytes))
        image.save(GENERATED_IMAGE_PATH)
        return "Image generated and saved as generated.png"
    
    except Exception as e:
        return f"Error generating image: {e}"
    
def chunk_text(text, max_words=700):
    words = text.split()
    for i in range(0, len(words), max_words):
        yield " ".join(words[i:i+max_words])


@tool
def text_summarization(text: str) -> str:
    """Summarizes long text locally with chunking. Use only for long text or explicit summary requests."""
    try:
        text = text.strip()
        if not text:
            return "No text provided to summarize."

        word_count = len(text.split())
        if word_count < 25:
            return f"Text is short ({word_count} words). No summary needed: {text}"

        prompt = f"""
        Summarize the following text into bullet points:
        {text}
        """

        chunks = list(chunk_text(prompt))
        summaries = []

        for chunk in chunks:
            summary = summarizer(
                chunk,
                max_length=150,
                min_length=8,
                do_sample=False
            )

            summaries.append(summary[0]["generated_text"])

        if len(summaries) > 1:
            combined = " ".join(summaries)

            final_summary = summarizer(
                combined,
                max_length=150,
                min_length=10,
                do_sample=False
            )

            return final_summary[0]["generated_text"]

        return summaries[0]

    except Exception as e:
        return f"Summarization error: {e}"
    

@tool
def email_summarization(text: str) -> str:
    """
    Summarizes email content for scheduling purposes.
    Extracts events, deadlines, financial alerts, and important updates.
    """

    try:
        text = text.strip()

        if not text:
            return "No email content provided."

        word_count = len(text.split())

        if word_count < 25:
            return f"Email content is short ({word_count} words). No summary needed."

        chunks = list(chunk_text(text))

        summaries = []

        for chunk in chunks:

            summary = summarizer(
                f"summarize: {chunk}",
                max_length=120,
                min_length=20,
                do_sample=False
            )

            summaries.append(summary[0]["generated_text"])

        # combine summaries
        combined_summary = " ".join(summaries)

        if len(summaries) > 1:

            final_summary = summarizer(
                f"summarize: {combined_summary}",
                max_length=120,
                min_length=20,
                do_sample=False
            )

            return final_summary[0]["generated_text"]

        return combined_summary

    except Exception as e:
        return f"Summarization error: {str(e)}"
    
@tool
async def add_memory(content: str, user_id: str = "User123"):
    """
    Store important information about the user in long-term memory.

    Use this tool when the user shares:
    - personal information
    - preferences
    - facts about themselves
    - anything that should be remembered later.

    Example:
    User: "My name is Tirumal"
    → add_memory("User's name is Tirumal", "User123", "profile")
    """
    try:
        await super_client.add(
            content=content,
            container_tag=user_id
        )
        return "Memory added successfully."
    except Exception as e:
        return f"Error adding memory: {e}"

@tool
async def retrieve_memory(query: str, user_id: str = "User123"):
    """
    Retrieve past memories related to the user's question.

    Use this tool when:
    - the user asks about past conversations
    - the user asks what you remember about them
    - the answer may exist in stored memory.
    """
    try:
        memories = super_client.search.memories(
                    q=query,
                    container_tag=user_id,
                    search_mode="hybrid",
                    limit=5
                )
        if inspect.isawaitable(memories):
            memories = await memories
        return memories
    except Exception as e:
        return f"Error retrieving memories: {e}"

@tool
async def create_calendar_event(event: dict):
    """
    Create a Google Calendar event.

    Expected input format:
    {
        "summary": "Meeting with John",
        "start": "2026-03-18T15:00:00+05:30",
        "end": "2026-03-18T16:00:00+05:30"
    }
    """

    try:
        access_token = user_tokens.get("default_user")

        if not access_token:
            return "User not authenticated. Please connect Google Calendar."

        payload = {
            "summary": event["summary"],
            "start": {
                "dateTime": event["start"],
                "timeZone": "Asia/Kolkata"
            },
            "end": {
                "dateTime": event["end"],
                "timeZone": "Asia/Kolkata"
            }
        }

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

        response = requests.post(url, headers=headers, json=payload)

        if not response.ok:
            return f"Failed to create event: {response.text}"

        return f"✅ Event created: {event['summary']}"

    except Exception as e:
        return f"Error creating event: {str(e)}"

@tool
async def get_calendar_events():
    access_token = user_tokens.get("default_user")

    if not access_token:
        return "User not authenticated. Please connect Google Calendar."

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

    params = {
        "maxResults": 10,
        "singleEvents": True,
        "orderBy": "startTime",
        "timeMin": "2026-03-17T00:00:00Z",
        "timeMax": "2026-03-18T23:59:59Z"
    }

    response = requests.get(url, headers=headers, params=params)

    return response.json()