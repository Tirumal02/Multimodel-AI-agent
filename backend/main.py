import redis 
from openai import OpenAI
from dotenv import load_dotenv
from langchain_ollama import ChatOllama
#from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage
from langchain_classic.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_classic.agents import create_tool_calling_agent, AgentExecutor
from chat_tools import web_search, image_generation, text_summarization, email_summarization, add_memory, retrieve_memory, create_calendar_event, get_calendar_events

load_dotenv(override=True)

class chatbot:
    def __init__(self):
        self.client = OpenAI()
        # self.chat_model = "gpt-4o-mini"
        # self.image_model = "gpt-image-1.5"
        self.chat_model = "llama3.1:latest"
        self.user_id = "User123"
        self.red = redis.Redis(host='localhost', port=6379, db=0)
        self.tools = [web_search, image_generation, text_summarization, add_memory, retrieve_memory]
        self.llm = ChatOllama(
            model=self.chat_model,
            temperature=0.7,
            max_tokens = 512
            )
        # self.llm = ChatOpenAI(
        #     model=self.chat_model,
        #     temperature=0.5,
        #     max_tokens = 512
        #     )
        self.prompt = ChatPromptTemplate.from_messages(
                [
                    ("system", """
                    You are a helpful AI assistant named Saarathi.

                    You have access to memory tools:

                    1. retrieve_memory → search past user memories
                    2. add_memory → store important user information

                    Before answering questions about the user, always try retrieving memory.

                    If the user shares personal information (name, preferences, etc.)
                    store it using the add_memory tool.

                    Use text_summarization only when the user asks for a summary
                    or the provided text is long. Do not summarize short user messages.
                    """),
                    MessagesPlaceholder(variable_name="chat_history"),
                    ("human", "{input}"),
                    ("placeholder", "{agent_scratchpad}"),
                ]
            )
    
    async def chat_bot(self, input):

        try:
            chat_history_raw = self.red.lrange(self.user_id, 0, -1)
            chat_history = []

            for msg in chat_history_raw:
                msg = msg.decode()

                if msg.startswith("Human:"):
                    chat_history.append(HumanMessage(content=msg.replace("Human:", "").strip()))
                elif msg.startswith("AI:"):
                    chat_history.append(AIMessage(content=msg.replace("AI:", "").strip()))

            agent = create_tool_calling_agent(
                llm = self.llm,
                tools = self.tools,
                prompt=self.prompt,
            )
            agent_executor = AgentExecutor(
                agent=agent,
                tools=self.tools,
                verbose=True,
                return_intermediate_steps=True,
                max_iterations=5,
                early_stopping_method="generate",
            )
            response = await agent_executor.ainvoke({"input": input,"chat_history": chat_history})
            image_generated_now = any(
                step[0].tool == "image_generation"
                for step in response.get("intermediate_steps", [])
            )
            self.red.rpush(self.user_id, f"Human: {input}")
            self.red.rpush(self.user_id, f"AI: {response.get('output', '')}")
            return {
                "response": response.get("output", ""),
                "image_generated": image_generated_now,
            }
        
        except Exception as e:
            print(f"Error creating agent: {e}")
            return {
                "response": "Sorry, I ran into an error while processing your request.",
                "image_generated": False,
            }

class gmail_agent:
    def __init__(self):
        self.tools = [web_search, email_summarization, add_memory, retrieve_memory, create_calendar_event, get_calendar_events]
        # self.llm = ChatOpenAI(
        #     model="gpt-4o-mini",
        #     temperature=0.5,
        #     max_tokens = 512
        #     )
        self.llm = ChatOllama(
            model="llama3.1:latest",
            temperature=0.7,
            max_tokens = 512
            )
        self.prompt = ChatPromptTemplate.from_messages(
                        [
                            ("system",
                            """
                            You are an AI productivity assistant named Saarathi.

                            Your job is to analyze the user's recent emails and extract important information
                            to organize their tasks and schedule in the user's calendar using create_calendar_event.

                            You have access to memory tools:

                            1. retrieve_memory → search past user memories
                            2. add_memory → store important user information

                            Instructions:

                            1. First check if there are previous email summaries using retrieve_memory.
                            2. Analyze the new emails.
                            3. Identify:
                            - meetings
                            - deadlines
                            - webinars/events
                            - financial notifications
                            4. Summarize the emails clearly.
                            5. If an email contains an actionable event (meeting, webinar etc.), mention it as a task.
                            6. Store important information using add_memory.
                            7. Read the user's calendar events using get_calendar_events and check for scheduling conflicts before suggesting any new tasks/events.
                            8. Schedule tasks in the user's calendar using create_calendar_event without conflicting with existing events.
                            """
                            ),
                            ("human", "Here are the user's latest emails:\n\n{emails}"),
                            ("placeholder", "{agent_scratchpad}")
                        ]
                    )
    async def summarize_emails(self, raw_emails):

        try:
           
            agent = create_tool_calling_agent(
                llm = self.llm,
                tools = self.tools,
                prompt=self.prompt,
            )
            agent_executor = AgentExecutor(
                agent=agent,
                tools=self.tools,
                verbose=True,
                return_intermediate_steps=True,
                early_stopping_method="generate",
            )
            response = await agent_executor.ainvoke({"emails": raw_emails})
            return {
                "response": response.get("output", ""),
            }
        
        except Exception as e:
            print(f"Error creating agent: {e}")
            return {
                "response": "Sorry, I ran into an error while processing your request.",
            }

    
if __name__ == "__main__":
    chatbot_instance = chatbot()
    print("Paste your text. Press ENTER twice to finish:\n")
    lines = []
    while True:
        line = input()
        if line == "":
            break
        lines.append(line)
    input_text = "\n".join(lines)
    response = chatbot_instance.chat_bot(input_text)
    print(response)
