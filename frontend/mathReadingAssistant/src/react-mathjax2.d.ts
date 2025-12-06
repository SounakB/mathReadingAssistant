declare module 'react-mathjax2' {
  import React from 'react';

  interface MathJaxContextProps {
    input?: string;
    children?: React.ReactNode;
  }

  interface MathJaxNodeProps {
    children?: React.ReactNode;
  }

  namespace MathJax {
    const Context: React.FC<MathJaxContextProps>;
    const Node: React.FC<MathJaxNodeProps>;
  }

  export default MathJax;
}
