# AURA-Ops — Service Dependency Graph (`SERVICE_DEPENDENCY_GRAPH.md`)

> **Last Updated:** 2026-12-24  
> **Module:** `backend/app/rca/dependency_graph.py` (`networkx.DiGraph`, version `graph-v1.0`)

---

## 1. Graph Direction Convention

Edge **`A -> B`** means **service `A` calls / depends on `B`**:
- **Downstream traversal** from `A`: finds dependencies `B` that could cause symptoms observed at `A`.
- **Upstream traversal** from `B`: finds callers `A` that may exhibit symptoms when `B` degrades.
- **Verified bidirectional cycle:** `catalog-service -> booking-service` and `booking-service -> catalog-service` (handled safely via visited-set BFS and bounded `nx.all_simple_paths`).

---

## 2. Actual `MyCineBook` Dependency Graph (`9` Nodes, `18` Edges)

```mermaid
flowchart LR
    FE["frontend (:80)"]
    GW["api-gateway (:8080)"]
    AUTH["auth-service (:8081)"]
    CAT["catalog-service (:8082)"]
    BOOK["booking-service (:8083)"]
    PAY["payment-service (:8084)"]
    NOTIF["notification-service (:8085 internal)"]
    ADMIN["admin-service (:8086)"]
    DB[("mysql-db (3307->3306, 5 schemas)")]

    FE --> GW
    GW --> AUTH
    GW --> CAT
    GW --> BOOK
    GW --> PAY
    GW --> ADMIN
    CAT <--> BOOK
    BOOK -.->|"optional"| NOTIF
    PAY --> BOOK
    ADMIN --> AUTH
    ADMIN --> CAT
    ADMIN --> BOOK
    AUTH -->|"cinebook_auth"| DB
    CAT -->|"cinebook_catalog"| DB
    BOOK -->|"cinebook_booking"| DB
    PAY -->|"cinebook_payment"| DB
    ADMIN -->|"cinebook_admin"| DB
```
