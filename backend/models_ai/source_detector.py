import os
def detect_source(input_data) ->dict:
    if isinstance(input_data, str) and input_data.startswith(("http://", "https://")):
        return {
            "source_type": "web",
            "content_type": "html",
            "source_name": input_data,
            "url": input_data,
        }
    
    if isinstance(input_data, str) and os.path.exists(input_data):
        ext = os.path.splitext(input_data)[1].lower().replace(".", "")
        content_type_map = {
            "pdf": "pdf",
            "docx": "docx",
            "txt": "plain_text",
            "html": "html",
        }
        return {
        "source_type": "file",
        "content_type": content_type_map.get(ext, ext),
        "source_name": os.path.basename(input_data),
        "path": input_data,
        }
    if isinstance(input_data, str):
        return {
            "source_type": "text",
            "content_type": "plain_text",
            "source_name": "manual_text",
            "text": input_data,
        }
    raise ValueError("Unsupported input source")