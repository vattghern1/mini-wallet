FROM alpine:3.23
RUN apk add --no-cache openssl
COPY scripts/prepare-jwt.sh /usr/local/bin/prepare-jwt
COPY scripts/init-compose-jwt.sh /usr/local/bin/init-compose-jwt
ENTRYPOINT ["sh", "/usr/local/bin/init-compose-jwt"]
