FROM nginx:1.26.1-alpine

EXPOSE 80

COPY conf.d/default.conf /etc/nginx/conf.d/default.conf

# Sphinx handbook HTML. CI's "Build Documentation" step builds
# docs/documentation into ./documentation here before this image is built;
# locally the committed .gitkeep keeps the COPY valid (docs then serve empty).
COPY documentation /usr/share/nginx/html/documentation
