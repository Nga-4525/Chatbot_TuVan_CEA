"""Giao diện Streamlit cho chatbot tư vấn khóa học của QNU."""

from collections import deque
import logging
import sys

if __name__ == "__main__" and "streamlit" not in sys.modules:
    from pathlib import Path
    import subprocess

    root = Path(__file__).resolve().parent

    if sys.platform == "win32":
        raise SystemExit(subprocess.call(
            ["cmd.exe", "/d", "/c", "RUN_CHATBOT.bat"],
            cwd=root
        ))

    from launcher import launch
    raise SystemExit(launch())
import streamlit as st

from src.chatbot import Chatbot


SUGGESTIONS = (
    ("school", "Các khóa học", "Trung tâm có những chương trình tiếng Anh nào?"),
    ("payments", "Học phí VSTEP", "Học phí VSTEP bao nhiêu?"),
    ("event", "Lịch học VSTEP", "Lịch học VSTEP thế nào?"),
    ("location_on", "Liên hệ", "Văn phòng Trung tâm Ngoại ngữ ở đâu, liên hệ thế nào?"),
)
LOGGER = logging.getLogger(__name__)

STYLES = """
<style>
    [data-testid="stAppViewContainer"],
    [data-testid="stHeader"],
    [data-testid="stBottom"] > div {
        background-color: #ffffff;
    }
    [data-testid="stMainBlockContainer"] {
        max-width: 58rem;
        padding-top: 4rem;
    }
    .cea-heading {
        background: radial-gradient(circle at 93% 105%, transparent 65px,
            #ffffff18 66px 88px, transparent 89px 111px, #ffffff12 112px 135px,
            transparent 136px), linear-gradient(115deg,#102e60,#11678b);
        border-radius: 1rem;
        color: #ffffff;
        font-size: clamp(1.3rem, 3vw, 2rem);
        line-height: 1.3;
        padding: 1.4rem 1.6rem;
        margin: 0 0 1rem;
    }
    .cea-heading small {
        display:block;
        font: 600 .82rem/1.5 sans-serif;
        color:#bdece9;
        margin-bottom:.6rem;
    }
    [data-testid="stBaseButton-secondary"] {
        background:white;
        border-color:#d4e2f3;
        color:#174f9e;
        border-radius:1rem;
        min-height:3rem;
    }
    [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
        background:#ecf9f6;
        border-color:#d4eee8;
    }
    [data-testid="stChatMessage"] {
        background-color: #eff6ff;
    }
    [data-testid="stChatMessage"] {
        border: 1px solid #dbe8fb;
        border-radius: 0.85rem;
    }
    [data-testid="stChatMessageContent"] a {
        color: #174f9e;
    }
    [data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"],
    [data-testid="stSidebar"] [data-testid="stHeading"] {
        color: #152b4b;
    }
    [data-testid="stSidebar"] button[kind="primary"] {
        background-color: #1756a9;
        border-color: #1756a9;
        color: #ffffff;
    }
    [data-testid="stSidebar"] button[kind="primary"] [data-testid="stMarkdownContainer"] {
        color: #ffffff;
    }
    [data-testid="stChatInput"] textarea {
        background-color: #ffffff;
        color: #152b4b;
    }
    [data-testid="stChatInput"] textarea::placeholder {
        color: #526784;
    }
    [data-testid="stChatInput"] button,
    [data-testid="stChatInput"] button:disabled {
        color: #1756a9;
    }
</style>
"""


@st.cache_resource
def load_chatbot():
    """Tải chỉ mục một lần và chia sẻ chatbot giữa các phiên Streamlit."""
    return Chatbot()


def show_reply(response):
    """Hiển thị câu trả lời đã được Core AI kiểm tra cùng các nguồn đi kèm."""
    st.markdown(response["answer"])
    if response["sources"]:
        with st.expander("Nguồn tài liệu tham khảo"):
            for source in response["sources"]:
                label = f'{source["title"]} ({source["id"]})'
                st.link_button(label, source["url"])


def main():
    st.set_page_config(page_title="Chatbot tư vấn khóa học QNU", page_icon="💬")
    st.html(STYLES)
    st.html('<h1 class="cea-heading"><small>Trung tâm Ngoại ngữ · Trường Đại học Quy Nhơn</small>'
            'Trợ lý tư vấn khóa học</h1>')

    try:
        bot = load_chatbot()
    except (OSError, ValueError, KeyError):
        LOGGER.exception("Không thể khởi tạo Core AI.")
        st.error("Không thể tải dữ liệu tư vấn. Hãy kiểm tra chỉ mục của dự án rồi tải lại trang.")
        return

    if "memory" not in st.session_state:
        st.session_state.memory = bot.new_session()
        st.session_state.transcript = deque(maxlen=st.session_state.memory.max_turns)

    memory = st.session_state.memory
    transcript = st.session_state.transcript
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.caption(f"Ghi nhớ tối đa {memory.max_turns} lượt trong phiên này.", width="content")
        if st.button("Trò chuyện mới", icon=":material/add_comment:"):
            st.session_state.memory = bot.new_session()
            transcript.clear()
            st.rerun()

    selected = None
    if not transcript:
        with st.chat_message("assistant"):
            st.markdown(
                "Xin chào! Bạn có thể hỏi về các khóa học, lịch học, học phí "
                "hoặc cách đăng ký tại Trung tâm Ngoại ngữ."
            )
        with st.container(horizontal=True):
            for icon, label, prompt in SUGGESTIONS:
                if st.button(label, icon=f":material/{icon}:"):
                    selected = prompt

    for question, response in transcript:
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            show_reply(response)

    query = st.chat_input("Nhập câu hỏi của bạn…") or selected
    if query and (question := query.strip()):
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Đang tìm thông tin…"):
                    response = bot.respond(question, memory)
            except (OSError, ValueError, KeyError):
                LOGGER.exception("Core AI không thể xử lý câu hỏi.")
                st.error("Chưa thể xử lý câu hỏi này. Bạn có thể thử gửi lại.")
                return

            if response["status"] in {"reset", "forgotten"}:
                transcript.clear()
            transcript.append((question, response))
            st.rerun()


if __name__ == "__main__":
    main()

