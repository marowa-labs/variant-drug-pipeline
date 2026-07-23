FROM python:3.11-slim

RUN pip install streamlit pandas requests

COPY app.py /app/app.py
COPY bin/filter_drugs.py /app/bin/filter_drugs.py

WORKDIR /app

EXPOSE 8501

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
