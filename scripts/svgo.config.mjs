const exporterAttrs = { name: 'removeAttrs', params: { attrs: ['path:p-id', 'svg:desc:Created with ImageToolbox .*'] } };

export default {
  multipass: true,
  floatPrecision: 12,
  plugins: process.env.SVG_OPTIMIZE_SAFE === '1' ? [
    exporterAttrs,
    'removeXMLProcInst',
    'removeComments',
    'removeMetadata',
    'removeEmptyContainers',
    'removeDeprecatedAttrs',
    'removeUnusedNS',
  ] : [
    exporterAttrs,
    {
      name: 'preset-default',
      params: {
        overrides: {
          // Preserve accessibility information that pixel comparison cannot verify.
          cleanupIds: false,
          removeDesc: false,
        },
      },
    },
  ],
  js2svg: { eol: 'lf', finalNewline: true },
};
