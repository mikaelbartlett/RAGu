FROM node:20-alpine

RUN npm install -g live-server

WORKDIR /app

COPY frontend/entrypoint.sh /usr/local/bin/frontend-entrypoint.sh
RUN chmod +x /usr/local/bin/frontend-entrypoint.sh

EXPOSE 4173

CMD ["/usr/local/bin/frontend-entrypoint.sh"]
