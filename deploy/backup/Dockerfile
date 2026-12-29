FROM postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325

RUN apk add --no-cache gnupg rclone && install -d -o postgres -g postgres -m 700 /backups /work
COPY backup.sh /usr/local/bin/backup
RUN chmod 755 /usr/local/bin/backup

USER postgres
ENTRYPOINT ["backup"]
CMD ["loop"]
