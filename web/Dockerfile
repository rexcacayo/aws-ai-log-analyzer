FROM node:22-bookworm-slim AS build
WORKDIR /app
ARG AI_LOG_ANALYZER_API_URL=http://backend:8000
ENV AI_LOG_ANALYZER_API_URL=$AI_LOG_ANALYZER_API_URL
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/app/ app/
COPY web/next.config.mjs web/tsconfig.json ./
COPY LICENSE ./
RUN npm run build

FROM node:22-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build --chown=node:node /app /app
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=3s CMD ["node", "-e", "fetch('http://127.0.0.1:3000').then(r=>{if(!r.ok)process.exit(1)}).catch(()=>process.exit(1))"]
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0"]
