import os
from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings, ChatOpenAI

# Load .env file
load_dotenv()

# Just the variable name
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")  

#  Pass the Open Ai Key variable
embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY) 
llm = ChatOpenAI(openai_api_key=OPENAI_API_KEY, model="gpt-3.5-turbo") 

print("Setup successful")
