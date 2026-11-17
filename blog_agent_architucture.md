# Blog Generation Agent --- System Architecture

This document describes the component architecture and execution flow of
the blog-generation agent.

## 1. High-Level Architecture

``` mermaid
flowchart TB
    USER[User Input<br/>Topic · Audience · Tone · Length]
    ROUTER[Router / Classifier]

    USER --> ROUTER

    subgraph INPUT_PATHS[Input and Research Layer]
        direction LR

        subgraph RESEARCH_PATH[Option 1 — Research]
            RESEARCHER[Researcher Agent]
            QUERY[Search Query Builder]
            TAVILY[Tavily Search Tool]
            EXTRACT[Extract and Rank Sources]
            RESEARCH_DATA[Structured Research Data]

            RESEARCHER --> QUERY
            QUERY --> TAVILY
            TAVILY --> EXTRACT
            EXTRACT --> RESEARCH_DATA
        end

        DIRECT[Option 2 — Direct Generation<br/>Topic and User Context]
    end

    ROUTER -->|Research mode| RESEARCHER
    ROUTER -->|Direct mode| DIRECT

    subgraph ORCHESTRATION[Orchestration Layer]
        ORCHESTRATOR[Orchestrator Agent]
        PLANNER[Planner Agent]
        OUTLINE[Blog Outline]
        TASKS[Task Decomposition]
        DISPATCH[Map / Worker Dispatcher]

        ORCHESTRATOR --> PLANNER
        PLANNER --> OUTLINE
        OUTLINE --> TASKS
        TASKS --> DISPATCH
    end

    RESEARCH_DATA -->|Research context| ORCHESTRATOR
    DIRECT -->|Topic and context| ORCHESTRATOR

    subgraph EXECUTION[Parallel Execution Layer]
        direction LR
        W1[Worker 1<br/>Task 1]
        W2[Worker 2<br/>Task 2]
        W3[Worker 3<br/>Task 3]
        WN[Worker N<br/>Task N]
    end

    DISPATCH --> W1
    DISPATCH --> W2
    DISPATCH --> W3
    DISPATCH --> WN

    subgraph REDUCTION[Reduction and Content Assembly Layer]
        REDUCE[Reduce Node<br/>Collect Worker Results]
        MERGE[Merge Sections in Planned Order]
        QA[Content Quality Check]
        SEO[SEO Optimization]

        REDUCE --> MERGE
        MERGE --> QA
        QA --> SEO
    end

    W1 --> REDUCE
    W2 --> REDUCE
    W3 --> REDUCE
    WN --> REDUCE

    subgraph MEDIA[Image and Publishing Layer]
        IMAGE_PLAN[Image Decision Agent]
        PROMPTS[Image Prompt Builder]
        IMAGE_GEN[Image Generation Service]
        PLACEMENT[Image Placement]
        FORMAT[Final Blog Formatter]
        OUTPUT[Final Blog<br/>Markdown / HTML]

        IMAGE_PLAN --> PROMPTS
        PROMPTS --> IMAGE_GEN
        IMAGE_GEN --> PLACEMENT
        PLACEMENT --> FORMAT
        FORMAT --> OUTPUT
    end

    SEO --> IMAGE_PLAN

    classDef input fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e,stroke-width:1.5px;
    classDef agent fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:1.5px;
    classDef worker fill:#ede9fe,stroke:#7c3aed,color:#4c1d95,stroke-width:1.5px;
    classDef process fill:#f1f5f9,stroke:#64748b,color:#0f172a,stroke-width:1.5px;
    classDef output fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px;

    class USER,ROUTER,DIRECT input;
    class RESEARCHER,ORCHESTRATOR,PLANNER agent;
    class W1,W2,W3,WN worker;
    class QUERY,TAVILY,EXTRACT,RESEARCH_DATA,OUTLINE,TASKS,DISPATCH,REDUCE,MERGE,QA,SEO,IMAGE_PLAN,PROMPTS,IMAGE_GEN,PLACEMENT,FORMAT process;
    class OUTPUT output;
```

## 2. Component Responsibilities

  -------------------------------------------------------------------------
  Component         Responsibility      Input             Output
  ----------------- ------------------- ----------------- -----------------
  Router /          Selects research or User request      Selected route
  Classifier        direct-generation                     
                    mode                                  

  Researcher Agent  Prepares research   Topic and         Search queries
                    queries and         constraints       
                    coordinates                           
                    research                              

  Tavily Search     Retrieves web       Search queries    Search results
                    information                           and source URLs

  Research          Extracts, ranks,    Search results    Structured
  Processor         and structures                        research data
                    findings                              

  Orchestrator      Coordinates the     Topic and         Planning request
  Agent             blog-generation     optional research 
                    workflow            data              

  Planner Agent     Creates the outline Topic and         Outline and task
                    and breaks it into  research context  list
                    tasks                                 

  Map / Dispatcher  Assigns one task to Task list         Worker
                    one worker                            invocations

  Workers           Write their         One task plus     Section content
                    assigned blog       shared context    
                    sections                              

  Reduce Node       Collects completed  Worker results    Combined worker
                    worker outputs                        results

  Merge Node        Arranges sections   Combined worker   Draft blog
                    in the planned      results           
                    order and resolves                    
                    overlap                               

  Quality Checker   Checks              Draft blog        Reviewed draft
                    completeness,                         
                    consistency, and                      
                    writing quality                       

  SEO Optimizer     Improves headings,  Reviewed draft    SEO-ready draft
                    keywords, and                         
                    metadata                              

  Image Decision    Decides whether and SEO-ready draft   Image plan
  Agent             where images add                      
                    value                                 

  Image Generator   Generates requested Image prompts     Image assets
                    images                                

  Image Placement   Inserts image       Draft and image   Blog with images
                    references at       assets            
                    planned positions                     

  Final Formatter   Produces the        Completed blog    Final Markdown /
                    requested output                      HTML
                    format                                
  -------------------------------------------------------------------------

## 3. Important Execution Rules

1.  **Research route:**
    `Router → Researcher → Tavily → Research Processor → Orchestrator`.
2.  **Direct route:** `Router → Orchestrator`.
3.  The Researcher does **not** connect directly to the Reduce Node or
    Reducer Subgraph.
4.  The Orchestrator receives the topic and optional research data, then
    asks the Planner to create the outline and task list.
5.  The dispatcher creates one worker invocation per task. Workers can
    execute in parallel.
6.  Only worker outputs are sent to the Reduce Node.
7.  The Reduce Node and downstream content pipeline assemble, validate,
    optimize, illustrate, and format the final blog.

## 4. Suggested Shared State

A LangGraph state can carry the data between nodes:

``` python
from typing import TypedDict, Annotated
import operator

class BlogState(TypedDict, total=False):
    topic: str
    mode: str
    audience: str
    tone: str
    target_word_count: int

    research_data: list
    source_urls: list

    blog_outline: list
    tasks: list
    worker_outputs: Annotated[list, operator.add]

    merged_content: str
    quality_feedback: str
    seo_metadata: dict

    image_plan: list
    generated_images: list
    final_blog: str
```

For parallel workers, configure the state reducer for `worker_outputs`
so results are accumulated rather than overwritten. Each worker should
return a compatible state update, and the merge step should order
sections using their task or section identifiers.

## 5. Architecture at a Glance

``` text
USER
  |
  v
ROUTER / CLASSIFIER
  |
  +---- Research ----> RESEARCHER ----> TAVILY ----> RESEARCH DATA --+
  |                                                                  |
  +---- Direct: TOPIC ------------------------------------------------+
                                                                     |
                                                                     v
                                                            ORCHESTRATOR
                                                                     |
                                                                  PLANNER
                                                                     |
                                                               TASK LIST
                                                                     |
                                                            MAP / DISPATCH
                                                                     |
                                      +------------------------------+------------------+
                                      |                              |                  |
                                      v                              v                  v
                                   WORKER 1                       WORKER 2           WORKER N
                                      |                              |                  |
                                      +------------------------------+------------------+
                                                                     |
                                                                     v
                                                               REDUCE NODE
                                                                     |
                                                                MERGE CONTENT
                                                                     |
                                                               QUALITY CHECK
                                                                     |
                                                               SEO OPTIMIZATION
                                                                     |
                                                            DECIDE IMAGE NEEDS
                                                                     |
                                                            GENERATE AND PLACE
                                                                     |
                                                              FINAL FORMATTER
                                                                     |
                                                                 FINAL BLOG
```
