FROM eclipse-temurin:17-jre
ARG LANGUAGETOOL_VERSION=6.6
RUN apt-get update && apt-get install -y --no-install-recommends curl unzip && \
    curl --fail --location --retry 3 "https://languagetool.org/download/LanguageTool-${LANGUAGETOOL_VERSION}.zip" -o /tmp/languagetool.zip && \
    unzip -q /tmp/languagetool.zip -d /opt && \
    mv /opt/LanguageTool-* /opt/languagetool && \
    rm /tmp/languagetool.zip && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/languagetool
EXPOSE 8010
CMD ["java", "-Xmx768m", "-cp", "languagetool-server.jar", "org.languagetool.server.HTTPServer", "--port", "8010", "--public"]
