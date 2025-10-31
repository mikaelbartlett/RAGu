flowchart TD
      subgraph CV_Generation["CV Generation Pipeline"]
          A[persona data<br/>cvs/data/personas.yaml] --> B[Typer CLI<br/>render_cvs.py]
          A --> C[Headshot generator\nscripts/cli/headshot.py]
          B --> D[Gemini text model<br/>structured JSON]
          D & C --> E[Add headshot<br/>structured JSON]
          E --> F[Jinja templates<br/>HTML layouts]
          F --> G[WeasyPrint<br/>PDF export]
          G --> H[Output PDFs<br/>cvs/output/pdf/*.pdf]
          E --> I[Stored JSON<br/>cvs/output/pdf/json/*.json]
      end

      subgraph Ingestion["RAG Ingestion Service"]
          H --> AI[LangChain PyPDFLoader<br/>chunk splitting]
          AI --> BI[Gemini embeddings<br/>gemini-embedding-001]
          BI --> BJ[Postgres + pgvector<br/>documents & vectors]
      end

      subgraph API["FastAPI Backend"]
          BJ --> CA[Retriever<br/>cosine search via pgvector]
          CA --> CB[Prompt composer<br/>grounded context]
          CB --> CC[Gemini chat model<br/>gemini-flash-latest]
          CC --> CD[Answer JSON<br/>answer + sources + context]
      end

      subgraph Frontend["Chat UI"]
          CD --> DA[Vanilla JS client<br/>frontend/js/chat.js]
          DA --> DB[User question<br/>POST /chat]
          DB --> CA
      end

      style CV_Generation fill:#f0f8ff,stroke:#4682b4,stroke-width:1px
      style Ingestion fill:#fdf5e6,stroke:#cd853f,stroke-width:1px
      style API fill:#f5f5f5,stroke:#696969,stroke-width:1px
      style Frontend fill:#fff0f5,stroke:#c71585,stroke-width:1px
