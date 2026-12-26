from utils.audio_processor import process_input
from core.transcribe import transcribe_all_chunks

url = "https://www.youtube.com/watch?v=KuWj7_HO6i4"

# Download audio and create chunks
chunks = process_input(url, chunk_length_min=10)

# Transcribe all chunks
text = transcribe_all_chunks(chunks)

# Display result
print("\nFinal Transcription:\n")
print(text)
