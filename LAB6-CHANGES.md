# Lab 6 — Inventory integration and containerization

## Branches and changes

The integration starts at upstream `main` commit `3a8eeb2`, which already contains the team's Lab 5 gateway and service registry and several Lab 6 container definitions. Hajar's Inventory service came from `origin/inventory-service` at `0069091`. That branch has separate Git history and also contains a frontend. The Inventory application and requirements were imported under `inventory-service/`, excluding the branch's tracked environment file, data files and Python caches.

- Inventory runs FastAPI on port 8083 and gRPC on port 50051. The original `CheckStock` call remains available. Orders can now call `Check`, `Reserve` and `Release` over gRPC using the same stock logic as the REST endpoints.
- Compose connects Orders to Inventory over the internal network, starts MySQL before Inventory, and uses a named volume for inventory data. The inventory table starts empty on a new database. Load stock for catalog product IDs before exercising checkout.
- The gateway seeds its in-memory service registry with internal Compose addresses at startup. Existing registration, lookup and deletion endpoints remain available.
- Compose now loads successfully, waits for RabbitMQ before starting Payments and Shipping, and persists their SQLite files under their mounted data directories. Analytics runs as a Kafka consumer using Kafka's Compose hostname.

## Dockerfile decisions

A VM per service would package the complete runtime, but each VM would boot and maintain its own operating system. Containers package the application and runtime while sharing the host kernel, which reduces startup time and the per-service resource overhead.

Inventory uses Python 3.13 on Debian Slim with FastAPI, Uvicorn, SQLAlchemy, PyMySQL, python-dotenv, gRPC and Protobuf. Its image works in `/app`, installs dependencies before copying the application so source edits can reuse the dependency layer, and omits local settings, caches and databases. The checked-in gRPC stubs run directly, so there is no separate application build stage. `EXPOSE` documents the HTTP and gRPC ports. A host port is published only when mapped explicitly.

## Build and verify

```sh
docker build -t msoa-lab6/inventory-service:1.0 ./inventory-service
docker compose config --quiet
docker compose -f compose.yaml -f compose.local.yaml config --quiet
docker compose -f compose.yaml -f compose.local.yaml up -d --build
curl -f http://localhost:8080/registry/services
curl -f http://localhost:8080/inventory
```

The gateway is available on host port 8080 by default. Shipping and RabbitMQ management are also available on the host loopback interface for local checks. Inside Compose, use service DNS names such as `inventory-service:50051`; localhost refers to the current container. MySQL, Kafka, RabbitMQ and the stateful applications use named volumes.

## Deploy from the registry

After authenticating to Docker Hub, tag and push the four new or changed images listed below to namespaces the team can pull from. Set the corresponding variables in the deployment machine's `.env` to those published tags.

| Variable | Local image |
| --- | --- |
| `INVENTORY_IMAGE` | `msoa-lab6/inventory-service:1.0` |
| `ANALYTICS_IMAGE` | `msoa-lab6/analytics-service:1.0` |
| `GATEWAY_IMAGE` | `msoa-lab6/api-gateway:1.1` |
| `SHIPPING_IMAGE` | `msoa-lab6/shipping-service:1.1` |

For example, replace `YOUR_DOCKERHUB_USER` with a namespace you can publish to.

```sh
docker tag msoa-lab6/inventory-service:1.0 YOUR_DOCKERHUB_USER/inventory-service:1.0
docker push YOUR_DOCKERHUB_USER/inventory-service:1.0
```

A teammate can confirm registry access with `docker pull YOUR_DOCKERHUB_USER/inventory-service:1.0`. With all image variables set and credentials available where needed, `docker compose up -d --pull missing` launches from images without the source tree. Set the database and broker passwords and the Auth JWT secret in the deployment environment.

## Verification status

Both Compose configurations passed syntax validation. Inventory REST and gRPC were smoke-tested against a temporary SQLite database. The Docker engine was stopped, so image builds, MySQL and broker integration, and full-stack deployment are pending. The new images have not been published.
