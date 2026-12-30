import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import StepArt from './StepArt';

describe('StepArt', () => {
    it.each([
        'meal', 'clothes', 'wash', 'teeth', 'toilet', 'print', 'handwash', 'snack', 'homework', 'free',
        'dinner', 'bath', 'nightclothes', 'nightteeth', 'sleep', 'night',
    ])('%s の絵がある', (name) => {
        const { container } = render(<StepArt name={name} />);
        expect(container.querySelector('img')?.getAttribute('src')).toContain(name);
    });

    it('絵の無いステップは星にする', () => {
        const { container } = render(<StepArt name="new_step" />);
        expect(container.querySelector('img')).toBeNull();
        expect(container.querySelector('svg')).not.toBeNull();
    });
});
