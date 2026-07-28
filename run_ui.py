import uvicorn
import logging

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("=" * 50)
    print("  DirectorAI Backend — http://127.0.0.1:8000")
    print("  Frontend Dev Server — http://localhost:5173")
    print("  Run: cd frontend && npm run dev")
    print("=" * 50)
    # Start the FastAPI server on port 8000
    uvicorn.run("directorai.ui.server:app", host="127.0.0.1", port=8000, reload=True)
