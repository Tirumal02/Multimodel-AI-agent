import requests
import streamlit as st
import time

st.title("Multimodal Agent Chatbot")


tab1, tab2 = st.tabs(["Chatbot", "Email Summarizer"])

# -------------------------------
# Chatbot Tab
# -------------------------------
with tab1:
    user_input = st.chat_input("Type your message here...")

    if user_input:

        response = requests.get(
            "http://localhost:8000/chatbot",
            params={"input_text": user_input}
        )

        if response.status_code == 200:

            data = response.json()

            st.write("Chatbot Response:", data.get("response", "No response received."))

            if data.get("image_generated", False):

                cache_buster = int(time.time() * 1000)

                image_url = f"http://localhost:8000/generated-image?ts={cache_buster}"

                st.image(image_url, caption="Generated Image")

        else:
            st.error("Error communicating with chatbot API")


# -------------------------------
# Email Summarizer Tab
# -------------------------------
with tab2:

    st.subheader("Email Summarizer")

    st.markdown(
        """
        ### Step 1: Connect Gmail
        Authenticate with your Google account first.
        """
    )

    login_url = "http://localhost:8000/google/login"

    st.link_button("Connect Gmail", login_url)

    st.markdown("### Step 2: Fetch Email Summary")

    if st.button("Get Latest Email Summary", key="EmailSummary"):

        with st.spinner("Fetching emails..."):

            email_response = requests.get(
                "http://localhost:8000/gmail/emails"
            )

        if email_response.status_code == 200:

            email_data = email_response.json()
            st.write(email_data)

            if isinstance(email_data, list):
                st.write("Latest Emails:")

                for email in email_data:
                    st.write(f"**Subject:** {email['subject']}")
                    st.write(f"From: {email['from']}")
                    st.write(f"Date: {email['date']}")
                    st.write(f"Body: {email['body']}")
                    st.write("---")


            with st.spinner("Summarizing emails..."):

                summary_response = requests.post(
                    "http://localhost:8000/summarize-emails",
                    json=email_data
                )

            if summary_response.status_code == 200:

                summary = summary_response.json().get(
                    "summary", "No summary returned"
                )

                st.success("Summary Generated")

                st.write(summary["response"])

            else:
                st.error("Error generating summary")

        else:
            st.error("Error retrieving emails from Gmail")
        
    st.markdown("### Step 3: Fetch Calendar Events")

    if st.button("Get Latest Calendar Events", key="Calendar"):

        with st.spinner("Fetching emails..."):

            calendar_response = requests.get(
                "http://localhost:8000/calendar/events"
            )

        if calendar_response.status_code == 200:

            calendar_data = calendar_response.json()
            for event in calendar_data:
                    st.write(f"**Title:** {event['title']}")
                    st.write(f"Start: {event['start']}")
                    st.write(f"End: {event['end']}")
                    st.write(f"Type: {event['type']}")
                    st.write("---")

    st.markdown("### Step 3: Create Calendar Events")
    if st.button("Create Calendar Event", key="CreateEvent"):

        with st.spinner("Creating event..."):

            event_response = requests.post(
                "http://localhost:8000/calendar/create"
            )

        if event_response.status_code == 200:
            st.success("Event created successfully")
        else:
            st.error("Error creating calendar event")