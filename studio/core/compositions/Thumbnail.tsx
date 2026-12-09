import React, { useMemo } from 'react';
import { getPack } from '../packs';

export type ThumbnailProps = { style: string; props: Record<string, unknown> };

export const Thumbnail: React.FC<ThumbnailProps> = ({ style, props }) => {
  const { thumbnail } = getPack(style);
  const parsed = useMemo(() => thumbnail.schema.parse(props), [thumbnail, props]);
  return <thumbnail.Component {...parsed} />;
};
