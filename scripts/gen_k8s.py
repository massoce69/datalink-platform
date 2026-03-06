#!/usr/bin/env python3
"""Generate valid Kubernetes manifests for Datalink Platform."""

k8s = """---
# Datalink Platform - Kubernetes Manifests
apiVersion: v1
kind: Namespace
metadata:
  name: datalink

---
apiVersion: v1
kind: ConfigMap
metadata:
  name: datalink-config
  namespace: datalink
data:
  POSTGRES_HOST: postgres-svc
  POSTGRES_PORT: "5432"
  POSTGRES_DB: datalink
  POSTGRES_USER: datalink
  NEO4J_URI: bolt://neo4j-svc:7687
  NEO4J_USER: neo4j
  ELASTICSEARCH_URL: http://elasticsearch-svc:9200
  ELASTIC_USER: elastic
  REDIS_URL: "redis://:redispass@redis-svc:6379"
  KAFKA_BOOTSTRAP_SERVERS: kafka-svc:9092
  SVC_AUTH: http://auth-svc:3001
  SVC_INGESTION: http://ingestion-svc:8000
  SVC_GRAPH: http://graph-svc:8000
  SVC_SEARCH: http://search-svc:8000
  SVC_ANALYTICS: http://analytics-svc:8000
  SVC_ML: http://ml-svc:8000
  SVC_ALERTS: http://alerts-svc:8000
  SVC_GEO: http://geo-svc:8000
  SVC_EXPORT: http://export-svc:8000
  SVC_COLLABORATION: http://collaboration-svc:8000
  SVC_NOTIFICATION: http://notification-svc:8000

---
apiVersion: v1
kind: Secret
metadata:
  name: datalink-secrets
  namespace: datalink
type: Opaque
stringData:
  JWT_SECRET: "REPLACE_ME"
  POSTGRES_PASSWORD: "REPLACE_ME"
  MONGO_PASSWORD: "REPLACE_ME"
  NEO4J_PASSWORD: "REPLACE_ME"
  ELASTIC_PASSWORD: "REPLACE_ME"
  REDIS_PASSWORD: "redispass"
"""

DEPLOY_TPL = """
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: datalink
spec:
  replicas: {replicas}
  selector:
    matchLabels:
      app: {name}
  template:
    metadata:
      labels:
        app: {name}
    spec:
      containers:
        - name: {name}
          image: datalink/{name}:latest
          ports:
            - containerPort: {port}
          envFrom:
            - configMapRef:
                name: datalink-config
            - secretRef:
                name: datalink-secrets{probe}
          resources:
            requests:
              cpu: {cpu_req}
              memory: {mem_req}
            limits:
              cpu: {cpu_lim}
              memory: {mem_lim}
---
apiVersion: v1
kind: Service
metadata:
  name: {name}-svc
  namespace: datalink
spec:
  selector:
    app: {name}
  ports:
    - port: {port}
      targetPort: {port}
"""

PROBE_TPL = """
          readinessProbe:
            httpGet:
              path: {path}
              port: {port}
            initialDelaySeconds: 10
            periodSeconds: 10"""

# Gateway
k8s += DEPLOY_TPL.format(
    name="gateway", port=3000, replicas=2,
    probe=PROBE_TPL.format(path="/api/health/live", port=3000),
    cpu_req="100m", mem_req="128Mi", cpu_lim="500m", mem_lim="512Mi"
)

# Auth
k8s += DEPLOY_TPL.format(
    name="auth", port=3001, replicas=2,
    probe=PROBE_TPL.format(path="/api/v1/auth/health", port=3001),
    cpu_req="100m", mem_req="128Mi", cpu_lim="500m", mem_lim="512Mi"
)

# Python microservices
for svc in ["ingestion","graph","search","analytics","ml","alerts","geo","export","collaboration","notification"]:
    k8s += DEPLOY_TPL.format(
        name=svc, port=8000, replicas=1, probe="",
        cpu_req="100m", mem_req="256Mi", cpu_lim="1000m", mem_lim="1Gi"
    )

# Frontend
k8s += DEPLOY_TPL.format(
    name="frontend", port=80, replicas=2,
    probe=PROBE_TPL.format(path="/", port=80),
    cpu_req="50m", mem_req="64Mi", cpu_lim="200m", mem_lim="256Mi"
)

k8s += """
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: datalink-ingress
  namespace: datalink
  annotations:
    nginx.ingress.kubernetes.io/proxy-body-size: "50m"
spec:
  ingressClassName: nginx
  rules:
    - host: datalink.example.com
      http:
        paths:
          - path: /api
            pathType: Prefix
            backend:
              service:
                name: gateway-svc
                port:
                  number: 3000
          - path: /
            pathType: Prefix
            backend:
              service:
                name: frontend-svc
                port:
                  number: 80

---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: gateway-hpa
  namespace: datalink
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: gateway
  minReplicas: 2
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
"""

with open("infrastructure/kubernetes/deployment.yaml", "w", newline="\n") as f:
    f.write(k8s)
print(f"Written {len(k8s)} chars")
