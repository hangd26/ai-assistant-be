# app/evaluation/workflow_runner.py
from typing import Dict, Any
#from app.graph.graph import graph  
import os
from dotenv import load_dotenv

from langchain_openai import ChatOpenAI # type: ignore
from langchain_core.messages import HumanMessage

load_dotenv()


def workflow_runner(input_data: Dict[str, Any]) -> Dict[str, Any]:
    from app.graph.graph import graph

    # Chỉ đưa ticket_type vào extracted_data khi có giá trị
    extracted = {
        "title": input_data.get("title", ""),
        "description": input_data.get("description", ""),
        "requested_by": input_data.get("created_by", "u-support-01"),
    }
    if input_data.get("ticket_type"):
        extracted["ticket_type"] = input_data["ticket_type"]

    initial_state = {
        "ticket_id": input_data.get("ticket_id", "eval-temp"),
        "status": "New",
        "extracted_data": extracted,
        "messages": [
            {
                "role": "user",
                "content": f"{input_data.get('title', '')}\n{input_data.get('description', '')}"
            }
        ],
        "current_user_id": input_data.get("created_by", "u-support-01"),
        "current_user_role": "support",
        "missing_fields": [],
        "tool_call_history": [],
    }

    config = {"configurable": {"thread_id": initial_state["ticket_id"]}}
    result = graph.invoke(initial_state, config)

    return {
        "status": result.get("status"),
        "tools_called": [
            call.get("tool") or call.get("name")
            for call in result.get("tool_call_history", [])
        ],
        "raw": result,
    }
    
    
    
def baseline_runner(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Baseline: gọi LLM 1 prompt duy nhất, không qua workflow/tool.
    """
    llm = ChatOpenAI(
        model="gpt-6-luna",
        api_key=os.getenv("OPENAI_API_KEY"),
        model_kwargs={
        "reasoning_effort": "none"
        }
    )

    title = input_data.get("title", "")
    description = input_data.get("description", "")

    prompt = f"""Bạn là trợ lý IT nội bộ. Hãy phân loại và đề xuất xử lý ticket sau.

Tiêu đề: {title}
Mô tả: {description}

Trả về đúng định dạng:
- Loại yêu cầu: (software_support / device_request / access_request)
- Mức ưu tiên: (low / medium / high / urgent)
- Hành động đề xuất: (mô tả ngắn)
- Có cần phê duyệt không: (có / không)
"""

    response = llm.invoke([HumanMessage(content=prompt)])

    return {
        "status": "Unknown",
        "tools_called": [],
        "raw": response.content,
    }
    
    
    
    
if __name__ == "__main__":
    test_input = {
        "title": "Không mở được Excel",
        "description": "File Excel báo lỗi khi mở",
        "created_by": "u-sender-01",
    }
    result = workflow_runner(test_input)
    print("=== WORKFLOW RESULT ===")
    print(result)