import datetime
from google.genai import types
import streamlit as st
import requests
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

def fetch_live_news(query, max_results=5):
    try:
        url = f'https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=en-NG&gl=NG&ceid=NG:en'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            root = ET.fromstring(resp.read())
        items = []
        for item in root.findall('.//item')[:max_results]:
            title = item.findtext('title', '')
            pub_date = item.findtext('pubDate', '')
            items.append(f'- {title} ({pub_date})')
        return '\n'.join(items) if items else 'No recent news headlines found.'
    except Exception:
        return 'Live news lookup unavailable.'

import time

from google import genai


# --- CONFIGURATION ---
try:
    GOOGLE_API_KEY = st.secrets["GOOGLE_API_KEY"]
    client = genai.Client(api_key=GOOGLE_API_KEY, http_options={'timeout': 10000})
except Exception as e:
    st.error("Missing API Key! Please add GOOGLE_API_KEY to your Streamlit secrets.")
    st.stop()

# --- APP STYLING ---
st.set_page_config(page_title="VeriFact AI", page_icon="🔍", layout="centered")

st.title("🔍 VeriFact AI")
st.markdown("### Global News & Misinformation Verifier")
st.info("Paste a headline or social media claim below to verify its accuracy.")

# --- HELPER FUNCTIONS ---
def get_fact_check(query):
    url = f"https://factchecktools.googleapis.com/v1alpha1/claims:search?query={query}&key={GOOGLE_API_KEY}"
    try:
        res = requests.get(url).json()
        return res.get("claims", [])
    except Exception:
        return []

def stream_text(text):
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.02)

# --- USER INTERFACE ---
user_input = st.text_area(
    "What would you like to verify?", 
    placeholder="e.g., Breaking: Government to impose a 50% tax on all internet usage starting tomorrow.",
    height=150
)

if st.button("Verify Claim", type="primary"):
    if not user_input.strip():
        st.warning("Please enter a claim first!")
    else:
        with st.status("🔍 Verifying Claim...", expanded=True) as status:
            st.write("Step 1: Searching global fact-check databases...")
            claims = get_fact_check(user_input)
            
            st.write("Step 2: Scanning live global news & running AI analysis (takes ~5-8s)...")
            current_date = datetime.date.today().strftime('%B %d, %Y')
            live_news = fetch_live_news(user_input)
            prompt = (f'Today is {current_date}. Here are live Google News headlines retrieved right now:\n{live_news}\n\nUse these live headlines and your knowledge to verify recent events accurately. ' + 
                f"Analyze this claim for misinformation potential: '{user_input}'. "
                "Structure your response with: \n"
                "1. Credibility Score (0-100%)\n"
                "2. Known logical fallacies found\n"
                "3. Comparison to common propaganda narratives.\n"
                "Keep it concise but detailed."
            )
            
            ai_text = ""
            models_to_try = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"]
            last_err = None
            for m in models_to_try:
                try:
                    response = client.models.generate_content(
                        model=m,
                        contents=prompt,
                        config=types.GenerateContentConfig(http_options={"timeout": 12000})
                    )
                    ai_text = response.text
                    status.update(label="? Analysis Complete!", state="complete", expanded=False)
                    break
                except Exception as e:
                    last_err = e
                    if any(code in str(e) for code in ["503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED"]):
                        st.write(f"?? `{m}` busy/limited, switching to backup model...")
                        continue
                    status.update(label="? AI Analysis Failed", state="error")
                    st.error(f"Error: {e}")
                    st.stop()
            if not ai_text:
                status.update(label="? AI Analysis Failed", state="error")
                st.error(f"All models unavailable. Last error: {last_err}")
                st.stop()
        # --- DISPLAY RESULTS ---
        st.divider()
        if claims:
            st.success("### ✅ Database Match Found")
            c = claims[0]
            review = c["claimReview"][0]
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Official Rating", review['textualRating'].upper())
            with col2:
                st.write(f"**Verified by:** {review['publisher']['name']}")
            st.write(f"**The Claim:** {c['text']}")
            st.link_button("Read Full Fact-Check Report", review['url'])
            st.divider()

        st.subheader("🤖 AI Credibility Report")
        st.write_stream(stream_text(ai_text))

st.divider()
st.caption("VeriFact v2.0 | 2026 Edition | Powered by Gemini 3 Flash & Google Fact Check Tools | Created by CYBERSLDER")
