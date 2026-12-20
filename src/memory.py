"""Bộ nhớ RAM dành riêng cho một phiên hội thoại."""

from collections import deque
from copy import copy, deepcopy
from dataclasses import asdict, dataclass, replace
from uuid import uuid4

from .learner_profile import LearnerProfile


@dataclass(frozen=True)
class Turn:
    original_query: str
    contextualized_query: str
    intent: str
    status: str


@dataclass(frozen=True)
class PendingQuestion:
    kind: str
    text: str


class ConversationMemory:
    """Giữ hồ sơ và lịch sử giới hạn theo số cặp hỏi–đáp."""

    def __init__(self, max_turns=10, session_id=None):
        """Tạo phiên rỗng với mã riêng và sức chứa lịch sử tùy chọn."""
        if not isinstance(max_turns, int) or isinstance(max_turns, bool) or max_turns < 1:
            raise ValueError("max_turns phải là số nguyên dương.")
        self.session_id = session_id or uuid4().hex
        self.max_turns = max_turns
        self.reset()

    def add_turn(self, turn):
        """Thêm lượt mới. deque tự bỏ lượt cũ nhất khi đầy."""
        self.conversation_history.append(turn)

    def history(self):
        """Trả bản sao lịch sử theo thứ tự từ cũ đến mới."""
        return [asdict(turn) for turn in self.conversation_history]

    def update_profile(self, changes):
        """Chép các trường có giá trị vừa được người dùng cung cấp."""
        values = {key: value for key, value in asdict(changes).items() if value is not None}
        self.learner_profile = replace(self.learner_profile, **values)

    def set_active_course(self, course_id):
        """Đổi chương trình đang bàn và bỏ tham chiếu so sánh cũ."""
        self.active_course = course_id
        self.comparison_courses = ()

    def forget(self, field):
        """Xóa một trường và xóa các bản ghi có thể còn giữ giá trị cũ."""
        self.learner_profile = replace(self.learner_profile, **{field: None})
        if field == "preferred_course":
            self.set_active_course(None)
        self.conversation_history.clear()
        self.last_intent = None
        self.last_recommendation = None
        self.pending_question = None

    def remember_recommendation(self, result):
        """Giữ bản sao kết quả cuối để các lượt sau không sửa nhầm."""
        self.last_recommendation = deepcopy(result)

    def draft(self):
        """Tạo bản trạng thái để xử lý lượt mới trước khi chốt phản hồi."""
        draft = copy(self)
        draft.conversation_history = self.conversation_history.copy()
        return draft

    def commit(self, draft):
        """Chốt bản trạng thái của đúng phiên sau khi phản hồi đã sẵn sàng."""
        if draft.session_id != self.session_id:
            raise ValueError("Bản trạng thái thuộc phiên khác.")
        vars(self).update(vars(draft))

    def reset(self):
        """Xóa toàn bộ trạng thái của phiên, giữ mã phiên và giới hạn lịch sử."""
        self.conversation_history = deque(maxlen=self.max_turns)
        self.learner_profile = LearnerProfile()
        self.active_course = None
        self.comparison_courses = ()
        self.last_intent = None
        self.pending_question = None
        self.last_recommendation = None
