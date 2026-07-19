import ollama

DEFAULT_MODEL = 'llama3'

class LLMManager:
    def __init__(self, model_name=DEFAULT_MODEL):
        self.model_name = model_name

    def chat(self, prompt):
        """Gọi Ollama Local để sinh câu trả lời"""
        try:
            response = ollama.generate(model=self.model_name, prompt=prompt)
            return response['response']
        except Exception as e:
            return f"Lỗi kết nối LLM: {e}"